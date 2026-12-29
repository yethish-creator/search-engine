import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from ddgs import DDGS


# "auto" waits on slow/failing engines (~30s per run); these two answer in ~1-2s.
BACKEND = "yahoo,bing"


def search(query: str, max_results: int = 5) -> list[dict]:
    return DDGS().text(query, max_results=max_results, backend=BACKEND)


def search_retry(query: str, max_results: int = 10, tries: int = 3) -> list[dict]:
    """ddgs sometimes raises 'No results found' for valid queries; retry a few times."""
    for i in range(tries):
        try:
            return search(query, max_results)
        except Exception as e:
            if i == tries - 1:
                print(f"[skip] {query!r}: {e}", file=sys.stderr)
            else:
                time.sleep(0.5)
    return []


# --- helpers ------------------------------------------------------------------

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


# --- company domain discovery ----------------------------------------------------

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
        return None
    # Prefer "<company>.<tld>" (google.com) over e.g. about.google / search.google.
    return max(counts, key=lambda d: (d.split(".")[0] == name, counts[d]))


CACHE_FILE = Path(__file__).with_name(".domain_cache.json")


def cached_domain(company: str) -> str | None:
    """A company's domain never changes, so only look it up once."""
    key = company.strip().lower()
    cache = json.loads(CACHE_FILE.read_text()) if CACHE_FILE.exists() else {}
    if key not in cache:
        domain = find_company_domain(company)
        if not domain:
            return None
        cache[key] = domain
        CACHE_FILE.write_text(json.dumps(cache, indent=2))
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
)
# Pages that are almost never study material.
NOISE_WORDS = ("terms", "privacy", "legal", "careers", "/jobs", "cookie", "login", "signin", "pricing",
               "licensing", "/dp/", "/gp/product",
               ".pdf", ".ppt", ".zip", "/redbooks", "redbooks.")


def build_queries(topic: str, domain: str) -> list[str]:
    return [f"site:{domain} " + t.format(topic=topic) for t in LEARNING_INTENTS]


def learning_score(url: str, title: str) -> int:
    text = (url + " " + title).lower()
    return sum(w in text for w in LEARNING_WORDS)


def study_materials(company: str, topic: str, domain: str | None = None, limit: int = 20) -> dict:
    domain = domain or cached_domain(company)
    if not domain:
        raise SystemExit(f"Could not detect {company}'s website; pass --domain.")

    hits: dict[str, dict] = {}
    queries = build_queries(topic, domain)
    # Queries are independent network calls: run them all at once.
    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        batches = list(pool.map(lambda q: search_retry(q, 10, tries=1), queries))
    for batch in batches:
        for r in batch:
            url = clean_url(r["href"])
            if not belongs_to(url, domain) or any(w in url.lower() for w in NOISE_WORDS):
                continue
            item = hits.setdefault(url, {"title": r["title"], "url": url, "hits": 0})
            item["hits"] += 1  # found by several phrasings -> more relevant

    ranked = sorted(
        hits.values(),
        key=lambda it: (it["hits"], learning_score(it["url"], it["title"])),
        reverse=True,
    )

    return {"company": company, "domain": domain, "topic": topic,
            "official": ranked[:limit]}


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
        a = p.parse_args(sys.argv[2:])

        res = study_materials(a.company, a.topic, a.domain, a.limit)
        if a.json:
            print(json.dumps(res, indent=2))
            return
        print(f"# {a.topic} study material from {a.company} ({res['domain']})\n")
        for it in res["official"]:
            print(f"- {it['title']}\n  {it['url']}")
    else:
        query = " ".join(sys.argv[1:]) or "your search query"
        print(json.dumps(search(query), indent=2))


if __name__ == "__main__":
    main()
    # print(find_company_domain("microsoft"))
    # print(search_retry("microsoft official website & only respond with the official domain", 1))
