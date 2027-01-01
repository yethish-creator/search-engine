"""Thin wrapper over ddgs: one search call, plus a retrying version."""

import json
import logging
import time

from ddgs import DDGS

from src.utils.logging_utils import heat, log, rgb

# "auto" waits on slow/failing engines (~30s per run); these two answer in ~1-2s.
BACKEND = "yahoo,bing"


def search(query: str, max_results: int = 5) -> list[dict]:
    log.debug("query: %s", query)
    start = time.perf_counter()
    results = DDGS().text(query, max_results=max_results, backend=BACKEND)
    secs = time.perf_counter() - start
    n = len(results)
    log.info("%s results in %s  %s",
             heat(f"{n:>2}", n, max_results, 0),
             heat(f"{secs:4.1f}s", secs, 1, 6),
             rgb(query, (150, 150, 150)))
    if log.isEnabledFor(logging.DEBUG):
        log.debug("raw results:\n%s", json.dumps(results, indent=2))
    return results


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
