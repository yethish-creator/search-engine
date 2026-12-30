"""URL helpers and company-domain discovery (with an on-disk cache)."""

import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from .search_client import search_retry
from .logging_utils import log, rgb

ROOT = Path(__file__).resolve().parent.parent
CACHE_FILE = ROOT / "data" / "domain_cache.json"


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
        CACHE_FILE.parent.mkdir(exist_ok=True)
        CACHE_FILE.write_text(json.dumps(cache, indent=2))
    else:
        log.info("domain cache hit: %s -> %s", key, cache[key])
    return cache[key]
