"""The page-research pipeline: official-site search, filtering, ranking, fallback."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from src.config import RESEARCH_DOMAINS_FILE
from src.dto.page_research_dto import (BatchLink, BatchPageResearchRequest,
                                       BatchPageResearchResponse, PageResearchLink,
                                       PageResearchRequest, PageResearchResponse)
from src.exceptions import DomainNotFoundError
from src.services.domain_service import belongs_to, cached_domain, clean_url
from src.services.relevance_service import (NOISE_WORDS, build_queries, in_headline,
                                            is_relevant, learning_score, topic_alias,
                                            topic_terms)
from src.services.search_service import search_retry
from src.utils.logging_utils import heat, log, rgb


def load_research_domains() -> tuple[list[str], int]:
    """Trusted research sites and the official-link count below which they're used."""
    if not RESEARCH_DOMAINS_FILE.exists():
        return [], 0
    cfg = json.loads(RESEARCH_DOMAINS_FILE.read_text(encoding="utf-8"))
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
            if not (in_headline(terms, r["title"], url, alias)
                    and is_relevant(terms, r["title"], url, snippet, alias=alias)):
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
    """One query per trusted research site, all in parallel. Big tutorial sites mention other
    topics in passing ("unlike arrays, trees..."), so relevance is judged on title + URL only."""
    queries = [f"site:{d} {topic}" for d in domains]
    log.info("searching %d trusted research sites", len(queries))
    return collect(run_parallel(queries), domains, topic, "trusted", use_snippet=False)


def page_research(req: PageResearchRequest) -> PageResearchResponse:
    """Find research links for `req.topic` on the company's site, then on trusted sites."""
    # Collapse stray whitespace/newlines (e.g. from a pasted multi-line argument).
    company, topic = " ".join(req.company.split()), " ".join(req.topic.split())
    domain = req.domain or cached_domain(company)
    if not domain:
        raise DomainNotFoundError(company)

    queries = build_queries(topic, domain)
    log.info("running %d queries in parallel on %s", len(queries), rgb(domain, (80, 220, 100)))
    official = collect(run_parallel(queries), [domain], topic, "official")[:req.limit]

    # Company site came up short: fill the remaining slots from trusted research sites.
    trusted: list[dict] = []
    trusted_domains, fallback_min = load_research_domains()
    if req.fallback and trusted_domains and len(official) < fallback_min:
        log.warning("only %d official links (< %d), falling back to trusted research sites",
                    len(official), fallback_min)
        seen = {it["url"] for it in official}
        trusted = [it for it in trusted_materials(topic, trusted_domains)
                   if it["url"] not in seen][:req.limit - len(official)]

    return PageResearchResponse(
        company=company, domain=domain, topic=topic,
        official=[PageResearchLink(**it) for it in official],
        trusted=[PageResearchLink(**it) for it in trusted],
    )


# One thread per topic. Each topic runs ~6 queries at once, so a full 10-topic batch is about
# 60 concurrent searches. Measured on 10 topics: 3 workers 11.9s, 6 workers 5.7s, 10 workers
# 4.0s, with no empty results. Lower this if the search engines start throttling.
BATCH_WORKERS = 10


def page_research_batch(req: BatchPageResearchRequest) -> BatchPageResearchResponse:
    """Run `page_research` for every topic and return {topic: [links]}."""
    company = " ".join(req.company.split())
    # Resolve the domain once, before the threads start (the cache file isn't thread-safe).
    domain = req.domain or cached_domain(company)
    if not domain:
        raise DomainNotFoundError(company)

    # Clean whitespace and drop duplicates (case-insensitive), keeping the first spelling.
    topics: dict[str, str] = {}
    for t in req.topics:
        cleaned = " ".join(t.split())
        if cleaned:
            topics.setdefault(cleaned.lower(), cleaned)
    ordered = list(topics.values())
    log.info("batch: %d topics on %s", len(ordered), rgb(domain, (80, 220, 100)))

    def one(topic: str) -> PageResearchResponse:
        return page_research(PageResearchRequest(company=company, topic=topic, domain=domain,
                                                 limit=req.limit, fallback=req.fallback))

    with ThreadPoolExecutor(max_workers=min(BATCH_WORKERS, len(ordered))) as pool:
        responses = list(pool.map(one, ordered))

    results = {
        r.topic: [BatchLink(**l.model_dump(), source="official") for l in r.official]
                 + [BatchLink(**l.model_dump(), source="trusted") for l in r.trusted]
        for r in responses
    }
    return BatchPageResearchResponse(company=company, domain=domain, results=results)
