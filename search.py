import argparse
import json
import logging
import math
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from ddgs import DDGS

from logger import heat, log, rgb, setup_logging


# "auto" waits on slow/failing engines (~30s per run); these two answer in ~1-2s.
BACKEND = "yahoo,bing"


def search(query: str, max_results: int = 5) -> list[dict]:
    log.debug("query: %s", query)
    start = time.perf_counter()
    searchdata = DDGS().text(query, max_results=max_results, backend=BACKEND)
    print("-"*40)
    print(searchdata, "\n\n")
    secs = time.perf_counter() - start
    n = len(searchdata)
    log.info("%s results in %s  %s",
             heat(f"{n:>2}", n, max_results, 0),
             heat(f"{secs:4.1f}s", secs, 1, 6),
             rgb(query, (150, 150, 150)))
    if log.isEnabledFor(logging.DEBUG):
        log.debug("raw results:\n%s", json.dumps(searchdata, indent=2))
    return searchdata


def search_retry(query: str, max_results: int = 10, tries: int = 3) -> list[dict]:
    """ddgs sometimes raises 'No results found' for valid queries; retry a few times."""
    for i in range(tries):
        try:
            return search(query, max_results)
        except Exception as e:
            if i == tries - 1:
                log.error("gave up on %r after %d tries: %s", query, tries, e)
            else:
                log.warning("try %d/%d failed for %r: %s", i + 1, tries, query, e)
                time.sleep(0.5)
    return []


# --- helpers ------------------------------------------------------------------------

def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def root_domain(host: str) -> str:
    """Approximate registrable domain: docs.aws.amazon.com -> amazon.com."""
    parts = host.split(".")
    # handle e.g. co.uk / com.au
    if len(parts) >= 3 and len(parts[-2]) <= 3 and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def belongs_to(url: str, domain: str) -> bool:
    h = host_of(url)
    return h == domain or h.endswith("." + domain)


def clean_url(url: str) -> str:
    return url.split("#")[0].rstrip("/")


# --- company domain discovery -------------------------------------------------------

def find_company_domain(company: str) -> str | None:
    """Most common root domain among results whose hostname contains the company name."""
    name = "".join(c for c in company.lower() if c.isalnum())
    results = search_retry(f"{company} official website", 5)
    counts = Counter(
        root_domain(host_of(r["href"]))
        for r in results
        if name in host_of(r["href"]).replace("-", "").replace(".", "")
    )
    if not counts:
        log.warning("no result host contains %r (%d results checked)", company, len(results))
        return None
    # Prefer "<company>.<tld>" (google.com) over e.g. about.google / search.google.
    best = max(counts, key=lambda d: (d.split(".")[0] == name, counts[d]))
    log.debug("domain candidates: %s -> %s", dict(counts), best)
    return best


CACHE_FILE = Path(__file__).with_name(".domain_cache.json")


def cached_domain(company: str) -> str | None:
    """A company's domain never changes, so only look it up once."""
    key = company.strip().lower()
    cache = json.loads(CACHE_FILE.read_text()) if CACHE_FILE.exists() else {}
    if key not in cache:
        log.info("domain cache miss for %s, looking it up", rgb(repr(company), (250, 210, 60)))
        domain = find_company_domain(company)
        if not domain:
            return None
        cache[key] = domain
        CACHE_FILE.write_text(json.dumps(cache, indent=2))
    else:
        log.info("domain cache hit: %s -> %s", key, cache[key])
    return cache[key]


# --- query building -----------------------------------------------------------------

# Phrasings that surface learning content on most company sites.
LEARNING_INTENTS = [
    "{topic}",
    "{topic} tutorial",
    "{topic} course",
    "{topic} learning path",
    "{topic} documentation guide",
    "what is {topic}",
]
# Words that tend to appear in URLs/titles of study material, on any site.
LEARNING_WORDS = (
    "learn", "tutorial", "course", "training", "guide", "docs", "documentation",
    "academy", "certification", "what-is", "what is", "introduction", "getting-started",
    "fundamentals", "basics", "overview",
    "/topics/", "/think/", "/articles/",
)
# Pages that are almost never study material.
NOISE_WORDS = ("terms", "privacy", "legal", "careers", "/jobs", "cookie", "login", "signin", "pricing",
               "licensing", "/dp/", "/gp/product",
               ".pdf", ".ppt", ".zip", "/redbooks", "redbooks.",
               # news, media, student-only gates and internal/test hosts
               "newsroom", "mediacenter", "/press", "/downloads/", "teleport.", "/tuition")


def build_queries(topic: str, domain: str) -> list[str]:
    return [f"site:{domain} " + t.format(topic=topic) for t in LEARNING_INTENTS]


STOPWORDS = {"a", "an", "and", "the", "of", "in", "on", "for", "to", "with", "is", "what", "how"}


# Generic words that describe *how* a topic is presented, not what it is about. Counting
# them lets "Tree Traversal Techniques" pass for "Array traversal techniques".
FILLER_WORDS = {
    "technique", "techniques", "method", "methods", "approach", "approaches", "concept",
    "concepts", "basic", "basics", "introduction", "intro", "overview", "fundamentals",
    "guide", "tutorial", "tutorials", "tips", "best", "practices", "explained", "learn",
    # "Sliding window foundations" must not accept "Windows Presentation Foundation"
    "foundation", "foundations", "essentials", "principles", "primer", "beginner", "beginners",
}


def core_words(topic: str, pattern: str = r"[a-z0-9+#]+") -> list[str]:
    """Topic words minus stopwords and fillers (kept as-is if nothing else is left)."""
    words = [w for w in re.findall(pattern, topic.lower()) if w not in STOPWORDS]
    return [w for w in words if w not in FILLER_WORDS] or words


def topic_terms(topic: str) -> list[re.Pattern]:
    """One pattern per meaningful topic word. Long words match by prefix, so
    'complexity' also matches 'complex', and short ones ('ai') match whole words only."""
    words = core_words(topic)
    return [
        re.compile(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])") if len(w) <= 3
        else re.compile(r"(?<![a-z0-9])" + re.escape(w[:6]))
        for w in words
    ]


def topic_alias(topic: str) -> re.Pattern | None:
    """Initials of a multi-word topic as an UPPERCASE whole-word pattern, so 'artificial
    intelligence' also matches 'AI' and 'machine learning' matches 'ML'. Case-sensitive on
    purpose: two initials like 'AT' (array traversal) would otherwise match the word 'at'."""
    words = core_words(topic, r"[a-z0-9]+")
    if len(words) < 2:
        return None
    return re.compile(r"(?<![A-Za-z0-9])" + "".join(w[0] for w in words).upper() + r"(?![A-Za-z0-9])")


def is_relevant(terms: list[re.Pattern], *texts: str, alias: re.Pattern | None = None) -> bool:
    """Keep a result only if enough topic words appear in its title/url/snippet:
    all of them for 1-2 word topics, at least 60% for longer ones. A match on the
    topic's initials (`alias`) counts as a full match."""
    if not terms:
        return True
    raw = " ".join(texts)
    if alias and alias.search(raw):
        return True
    text = raw.lower().replace("-", " ").replace("_", " ").replace("/", " ")
    found = sum(1 for t in terms if t.search(text))
    need = len(terms) if len(terms) <= 2 else math.ceil(len(terms) * 0.6)
    return found >= need


def learning_score(url: str, title: str) -> int:
    text = (url + " " + title).lower()
    return sum(w in text for w in LEARNING_WORDS)


STUDY_DOMAINS_FILE = Path(__file__).with_name("study_domains.json")


def load_study_domains() -> tuple[list[str], int]:
    """Trusted study sites and the official-link count below which they're used."""
    if not STUDY_DOMAINS_FILE.exists():
        return [], 0
    cfg = json.loads(STUDY_DOMAINS_FILE.read_text(encoding="utf-8"))
    return [d.lower() for d in cfg.get("domains", [])], int(cfg.get("fallback_min", 3))


def run_parallel(queries: list[str]) -> list[list[dict]]:
    """Queries are independent network calls: run them all at once."""
    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        return list(pool.map(lambda q: search_retry(q, 10, tries=2), queries))


def collect(batches: list[list[dict]], domains: list[str], topic: str, label: str,
            use_snippet: bool = True) -> list[dict]:
    """Filter (domain, noise, relevance), dedupe and rank results. `domains` is in
    priority order: on equal hits/score, a page from an earlier domain ranks first.
    `use_snippet=False` judges relevance on title + URL only (see trusted_materials)."""
    terms, alias = topic_terms(topic), topic_alias(topic)
    hits: dict[str, dict] = {}
    dropped = Counter()
    for batch in batches:
        for r in batch:
            url = clean_url(r["href"])
            site = next((d for d in domains if belongs_to(url, d)), None)
            if site is None:
                dropped["off-domain"] += 1
                log.debug("drop (off-domain): %s", url)
                continue
            if any(w in url.lower() for w in NOISE_WORDS):
                dropped["noise"] += 1
                log.debug("drop (noise): %s", url)
                continue
            # Drop pages that aren't about the topic (home pages, culture pages, ...)
            snippet = r.get("body", "") if use_snippet else ""
            if not is_relevant(terms, r["title"], url, snippet, alias=alias):
                dropped["not relevant"] += 1
                log.debug("drop (not relevant): %s", url)
                continue
            item = hits.setdefault(url, {"title": r["title"], "url": url, "site": site, "hits": 0})
            item["hits"] += 1  # found by several phrasings -> more relevant

    ranked = sorted(
        hits.values(),
        key=lambda it: (-it["hits"], -learning_score(it["url"], it["title"]),
                        domains.index(it["site"])),
    )
    total = sum(len(b) for b in batches)
    summary = ", ".join(f"{n} {why}" for why, n in dropped.items()) or "none"
    log.info("%s: %d raw results -> %s unique kept; dropped: %s", label, total,
             heat(str(len(ranked)), len(ranked), 10, 0), summary)
    return ranked


def trusted_materials(topic: str, domains: list[str]) -> list[dict]:
    """One query per trusted study site, all in parallel. Big tutorial sites mention other
    topics in passing ("unlike arrays, trees..."), so relevance is judged on title + URL only."""
    queries = [f"site:{d} {topic}" for d in domains]
    log.info("searching %d trusted study sites", len(queries))
    return collect(run_parallel(queries), domains, topic, "trusted", use_snippet=False)


def study_materials(company: str, topic: str, domain: str | None = None, limit: int = 20,
                    fallback: bool = True) -> dict:
    # Collapse stray whitespace/newlines (e.g. from a pasted multi-line argument).
    company, topic = " ".join(company.split()), " ".join(topic.split())
    domain = domain or cached_domain(company)
    if not domain:
        raise SystemExit(f"Could not detect {company}'s website; pass --domain.")

    queries = build_queries(topic, domain)
    log.info("running %d queries in parallel on %s", len(queries), rgb(domain, (80, 220, 100)))
    official = collect(run_parallel(queries), [domain], topic, "official")[:limit]

    # Company site came up short: fill the remaining slots from trusted study sites.
    trusted: list[dict] = []
    trusted_domains, fallback_min = load_study_domains()
    if fallback and trusted_domains and len(official) < fallback_min:
        log.warning("only %d official links (< %d), falling back to trusted study sites",
                    len(official), fallback_min)
        seen = {it["url"] for it in official}
        trusted = [it for it in trusted_materials(topic, trusted_domains)
                   if it["url"] not in seen][:limit - len(official)]

    return {"company": company, "domain": domain, "topic": topic,
            "official": official, "trusted": trusted}


# --- CLI ----------------------------------------------------------------------------

def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1 and sys.argv[1] == "study":
        p = argparse.ArgumentParser(prog="search.py study")
        p.add_argument("company", help='e.g. "IBM", "Google", "Microsoft"')
        p.add_argument("topic", help='e.g. "machine learning"')
        p.add_argument("--domain", help="company site, if auto-detect picks the wrong one")
        p.add_argument("--limit", type=int, default=10)
        p.add_argument("--json", action="store_true")
        p.add_argument("--no-fallback", action="store_true",
                       help="don't search trusted study sites when the company site comes up short")
        p.add_argument("--log-level", default=None,
                       help="DEBUG, INFO, WARNING, ERROR (default: $SEARCH_LOG_LEVEL or INFO)")
        a = p.parse_args(sys.argv[2:])
        setup_logging(a.log_level)

        res = study_materials(a.company, a.topic, a.domain, a.limit, fallback=not a.no_fallback)
        if a.json:
            print(json.dumps(res, indent=2))
            return
        print(f"# {res['topic']} study material from {res['company']} ({res['domain']})\n")
        if not res["official"]:
            print(f"No pages about '{res['topic']}' found on {res['domain']}.")
        for it in res["official"]:
            print(f"- {it['title']}\n  {it['url']}")
        if res["trusted"]:
            print("\n## From trusted study sites\n")
            for it in res["trusted"]:
                print(f"- {it['title']}  [{it['site']}]\n  {it['url']}")
    else:
        setup_logging()
        query = " ".join(sys.argv[1:]) or "your search query"
        print(json.dumps(search(query), indent=2))


if __name__ == "__main__":
    main()
    # print(find_company_domain("microsoft"))
    # print(search_retry("microsoft official website & only respond with the official domain", 1))
