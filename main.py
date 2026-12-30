"""Command line: `python main.py study <company> <topic>` or a plain search."""

import argparse
import json
import sys

from src.search_client import search
from src.logging_utils import setup_logging
from src.pipeline import study_materials


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    sys.stdout.reconfigure(encoding="utf-8")
    if argv and argv[0] == "study":
        p = argparse.ArgumentParser(prog="main.py study")
        p.add_argument("company", help='e.g. "IBM", "Google", "Microsoft"')
        p.add_argument("topic", help='e.g. "machine learning"')
        p.add_argument("--domain", help="company site, if auto-detect picks the wrong one")
        p.add_argument("--limit", type=int, default=10)
        p.add_argument("--json", action="store_true")
        p.add_argument("--no-fallback", action="store_true",
                       help="don't search trusted study sites when the company site comes up short")
        p.add_argument("--log-level", default=None,
                       help="DEBUG, INFO, WARNING, ERROR (default: $SEARCH_LOG_LEVEL or INFO)")
        a = p.parse_args(argv[1:])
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
        query = " ".join(argv) or "your search query"
        print(json.dumps(search(query), indent=2))


if __name__ == "__main__":
    main()
