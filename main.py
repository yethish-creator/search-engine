"""Command line: `python main.py page-research <company> <topic>` or a plain search."""

import argparse
import json
import sys

from src.dto import PageResearchRequest
from src.exceptions import DomainNotFoundError
from src.services.search_service import search
from src.services.page_research_service import page_research
from src.utils.logging_utils import setup_logging


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    sys.stdout.reconfigure(encoding="utf-8")
    if argv and argv[0] == "page-research":
        p = argparse.ArgumentParser(prog="main.py page-research")
        p.add_argument("company", help='e.g. "IBM", "Google", "Microsoft"')
        p.add_argument("topic", help='e.g. "machine learning"')
        p.add_argument("--search-by", default="company_domain",
                       choices=["company_domain", "study_domain", "social_domain"],
                       help="where to look: the company site (default), study sites only, "
                            "or discussion sites like Reddit/Glassdoor")
        p.add_argument("--domain", help="company site, if auto-detect picks the wrong one")
        p.add_argument("--limit", type=int, default=10)
        p.add_argument("--json", action="store_true")
        p.add_argument("--no-fallback", action="store_true",
                       help="don't search trusted research sites when the company site comes up short")
        p.add_argument("--log-level", default=None,
                       help="DEBUG, INFO, WARNING, ERROR (default: $SEARCH_LOG_LEVEL or INFO)")
        a = p.parse_args(argv[1:])
        setup_logging(a.log_level)

        try:
            res = page_research(PageResearchRequest(company=a.company, topic=a.topic, domain=a.domain,
                                               limit=a.limit, fallback=not a.no_fallback,
                                               search_by=a.search_by))
        except DomainNotFoundError as e:
            raise SystemExit(str(e))
        if a.json:
            print(res.model_dump_json(indent=2))
            return
        if res.search_by.value == "company_domain":
            print(f"# {res.topic} page research from {res.company} ({res.domain})\n")
            if not res.official:
                print(f"No pages about '{res.topic}' found on {res.domain}.")
            for it in res.official:
                print(f"- {it.title}\n  {it.url}")
        else:
            print(f"# {res.topic} page research ({res.search_by.value})\n")
        if res.trusted:
            print("\n## From trusted research sites\n" if res.official or res.search_by.value == "company_domain"
                  else "## Study sites\n")
            for it in res.trusted:
                print(f"- {it.title}  [{it.site}]\n  {it.url}")
        if res.social:
            print("## From discussion sites\n")
            for it in res.social:
                print(f"- {it.title}  [{it.site}]\n  {it.url}")
        if not (res.official or res.trusted or res.social):
            print("No matching pages found.")
    else:
        setup_logging()
        query = " ".join(argv) or "your search query"
        print(json.dumps(search(query), indent=2))


if __name__ == "__main__":
    main()
