# search-engine

A small command-line tool that finds **official page research** (tutorials, courses,
learning paths, explainers) for a topic on any company's website, using the
[`ddgs`](https://github.com/deedy5/ddgs) metasearch library. No API key is needed.

```
$ python main.py page-research IBM "artificial intelligence"

# artificial intelligence page research from IBM (ibm.com)

- What is artificial intelligence (AI)? - IBM
  https://www.ibm.com/think/topics/artificial-intelligence
- Get started with artificial intelligence - IBM Developer
  https://developer.ibm.com/learningpaths/get-started-artificial-intelligence
...
```

## Setup

Requires Python 3.10+ (developed on 3.14) and Windows, macOS or Linux.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt        # runtime only (CLI + API)
.venv\Scripts\python -m pip install -r requirements-dev.txt    # + debugpy, httpx (debugging, API tests)
```

On macOS/Linux use `.venv/bin/python` instead of `.venv\Scripts\python`.

## Usage

```powershell
.venv\Scripts\python main.py page-research <company> <topic> [--limit N] [--domain example.com] [--json] [--no-fallback] [--log-level DEBUG]
```

| Argument | Meaning |
|---|---|
| `company` | Company name, e.g. `IBM`, `Google`, `Cisco`. Used to detect the official website. |
| `topic` | What to research, e.g. `"machine learning"`. |
| `--limit N` | How many links to print (default 10). |
| `--domain` | Skip auto-detection and search this site, e.g. `--domain cisco.com`. |
| `--json` | Print JSON (`company`, `domain`, `topic`, `official[]`, `trusted[]`) instead of text. |
| `--no-fallback` | Only search the company site; never use the trusted research sites. |
| `--log-level` | `DEBUG`, `INFO` (default), `WARNING` or `ERROR`. Also settable with `SEARCH_LOG_LEVEL`. |

Any other arguments run a plain web search and print the raw ddgs results as JSON:

```powershell
.venv\Scripts\python main.py python ddgs library
```

Links come from the company's own domain first. When fewer than `fallback_min` (default 3)
official links survive filtering, the tool also searches the **trusted research sites** listed in
[config/research_domains.json](config/research_domains.json) (GeeksforGeeks, Programiz, W3Schools, freeCodeCamp,
cp-algorithms, Tutorialspoint, MDN, Wikipedia) and prints them under a separate
`## From trusted research sites` heading, tagged with the site. Edit that file to add or remove
sites or change the threshold; list order is the tie-break priority. It does **not** return
interview questions.

### Choosing where to search (`search_by`)

Some topics are better served by the company's site, others by study sites or by community
discussion. `search_by` picks the source (CLI: `--search-by`):

| `search_by` | Searches | `company` |
|---|---|---|
| `company_domain` (default) | The company's site, then the study sites if fewer than `fallback_min` links survive | required |
| `study_domain` | Only the sites in [config/research_domains.json](config/research_domains.json) | not needed |
| `social_domain` | Only the discussion sites in [config/social_domains.json](config/social_domains.json) (Reddit, Glassdoor, Blind, Hacker News, Stack Overflow, Quora, LeetCode, dev.to) | optional; added to the query for the sites listed under `company_scoped` (Glassdoor, Blind) |

Labels like `"study domain"` or `"Social-Domain"` are accepted too. Social results are judged on
title, URL and snippet (discussion titles often don't repeat the topic) and are returned in a
`social` list. Edit `social_domains.json` to change the sites; order is the tie-break priority.
Pages on social sites are user-written, so they're less reliable than official pages.

```powershell
.venv\Scripts\python main.py page-research IBM "interview experience" --search-by social_domain
```

## HTTP API

```powershell
.venv\Scripts\python -m uvicorn src.app:app --port 8000
```

Interactive docs are at `http://127.0.0.1:8000/docs`.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/page-research` | Find page research. JSON body: `topic` (required), `company` (required unless `search_by` is not `company_domain`), `search_by` (`company_domain` default / `study_domain` / `social_domain`), `domain`, `limit` (1-50, default 10), `fallback` (default `true`). |
| `POST` | `/api/page-research/batch` | Several topics at once. JSON body: `topics` (1-10), `company`, `search_by`, optional `domain`, `limit` (per topic), `fallback`. Returns `results` as `{topic: [links]}`; each link's `source` is `official`, `trusted` or `social`. |
| `GET` | `/api/health` | Liveness check. |

```powershell
curl -X POST http://127.0.0.1:8000/api/page-research -H "Content-Type: application/json" -d '{"company": "IBM", "topic": "artificial intelligence", "limit": 5}'
```

The response matches `PageResearchResponse` (`company`, `domain`, `topic`, `official[]`, `trusted[]`; each link has `title`, `url`, `site`, `hits`).
Missing or invalid parameters return `422`. A company whose website can't be detected returns `404` with `{"detail": "..."}`.

Batch request, for several topics on one company:

```powershell
curl -X POST http://127.0.0.1:8000/api/page-research/batch -H "Content-Type: application/json" -d '{"company": "IBM", "topics": ["artificial intelligence", "machine learning"], "limit": 3}'
```

```json
{
  "company": "IBM",
  "domain": "ibm.com",
  "results": {
    "artificial intelligence": [{"title": "...", "url": "...", "site": "ibm.com", "hits": 3, "source": "official"}],
    "machine learning": [{"title": "...", "url": "...", "site": "ibm.com", "hits": 2, "source": "official"}]
  }
}
```

`source` is `official` for the company's own site and `trusted` for the fallback sites. Official
links come first within each topic. Duplicate topics (ignoring case and extra whitespace) are
run once. A topic with no matches gets an empty list. The company's domain is looked up once
for the whole request, and every topic runs in its own thread (`BATCH_WORKERS`, default 10).
Ten topics took about 4s, against about 12s with 3 threads. If the search engines start
returning "No results found", lower `BATCH_WORKERS`.

The code is layered: the **controller** handles HTTP, the **service** holds the logic, and
**DTOs** define the request and response shapes. The CLI (`main.py`) calls the same service.

## How it works

`page_research()` in [src/services/page_research_service.py](src/services/page_research_service.py) runs these steps:

1. **Find the official domain** (`find_company_domain`). It searches `"<company> official
   website"` for 5 results and keeps results whose hostname contains the company name. It
   reduces them to root domains and picks the most common one. A `<company>.<tld>` domain
   wins ties, so Google resolves to `google.com` rather than `about.google`.
2. **Cache the domain** (`cached_domain`). The result is saved in `data/domain_cache.json`, so
   each company is looked up once. Delete that file (or one entry) to force a fresh lookup, for example
   after a wrong detection.
3. **Run six queries in parallel**, each restricted with `site:<domain>`:
   `{topic}`, `{topic} tutorial`, `{topic} course`, `{topic} learning path`,
   `{topic} documentation guide`, `what is {topic}`. A single phrasing misses material
   that another surfaces.
4. **Filter.** Results are dropped if they are outside the domain or match
   `NOISE_WORDS`: terms, privacy, careers, pricing, store listings, PDFs, `.ppt`, `.zip`
   and Redbooks. Then a **relevance check** (`is_relevant`) looks at the result's title, URL
   and snippet and keeps it only if it mentions the topic: every word for topics of 1-2
   words, at least 60% of the words for longer ones. Words of 4+ letters match by their first
   6 letters (`complexity` also matches `complex`), and words of 3 or fewer letters (`AI`,
   `C++`) must match whole. The check runs before ranking, so an off-topic page such as a
   home page cannot gain rank by appearing in several queries. If nothing passes, the tool
   prints `No pages about '<topic>' found on <domain>.` instead of unrelated links.
5. **Rank.** Pages are ordered by how many of the six queries returned them. A page found by
   several phrasings is probably a real learning page. Ties are broken by learning keywords
   (`learn`, `tutorial`, `course`, `training`, `guide`, ...) in the URL or title.
6. **Fallback.** If fewer than `fallback_min` official links are left, run one
   `site:<trusted site> {topic}` query per site in `research_domains.json`, in parallel (about
   2-3s more). Results pass the same noise and relevance filters, skip URLs already listed,
   and fill the remaining `--limit` slots.

Nothing in the code is specific to one company. To improve results, edit
`LEARNING_INTENTS`, `LEARNING_WORDS` or `NOISE_WORDS` in
[src/services/relevance_service.py](src/services/relevance_service.py).

## Speed

A full run takes about **2-4 seconds**. The same pipeline took about 30 seconds before the
changes below.

- **Search backend (`BACKEND = "yahoo,bing"` in `src/services/search_service.py`).** ddgs defaults to `backend="auto"`, which
  queries many engines and waits on the slow or failing ones. Measured on one query:
  `auto` about 11s, `yahoo` about 1.8s, `bing` about 9s, `google` about 11s. Brave, Mojeek,
  DuckDuckGo and Startpage failed from this machine. For a full run, `auto` took about
  30s and `yahoo,bing` took about 2s. Engine availability can change, so re-time it if
  speed drops.
- **Parallel queries.** The six queries run in a thread pool, so total time is the slowest
  query rather than the sum.
- **Domain cache.** Only the first lookup for a company costs the extra search.
- **Retries.** The research queries use `tries=2`. ddgs intermittently returns "No results
  found", so a query can fail on a given run. One retry kept every test run at 10 links, at
  about 2-4s. With `tries=1` a run occasionally dropped to 7 links.
- **Initials alias.** A topic's initials count as a match (`AI` for `artificial
  intelligence`). See [Link filtering](#link-filtering) below.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Could not detect <company>'s website; pass --domain.` | Detection found no domain containing the company name, or the lookup failed. Re-run, or pass `--domain`. |
| `[skip] '<query>': No results found.` on stderr | ddgs failed that query. Harmless if you still get your links. Raise `tries` if it happens often. |
| Wrong domain detected | Run with `--domain`, then delete the company's entry in `data/domain_cache.json`. |
| `No pages about '<topic>' found on <domain>.` | The company's site has no page about that topic. This is expected for niche topics on non-educational sites (for example, a trading firm's site and "asymptotic complexity"). Try a broader topic. |
| Fewer than 10 links | Several queries failed, or the topic has little content on that site. Re-run or raise `tries`. |
| Everything slow or failing | Engines may be rate-limiting you. Try `BACKEND = "auto"` and re-time it. |
| Garbled characters on Windows | The script sets stdout to UTF-8. When piping, also set `PYTHONUTF8=1`. |
| A title looks like several titles joined | That is how the search engine returned it. The URL is still correct. |

## Debugging in VS Code

The `.vscode/` folder is set up for debugging:

- `settings.json` points VS Code at `.venv\Scripts\python.exe`.
- `launch.json` has two configs. **"Page research: prompt for company + topic"** asks for a
  company and topic, then runs `main.py page-research`. **"API: uvicorn (reload)"** starts the HTTP
  server on port 8000. Both pass `-Xfrozen_modules=off` so
  breakpoints are reliable on Python 3.11+.
- `extensions.json` recommends the Python and debugpy extensions.

To debug: install the recommended extensions, set a breakpoint in any file under `src/`, press **F5**,
and enter a company and topic. The bottom-right interpreter should show `.venv`.

## Files

```
main.py                      command line (argument parsing and printing)
src/
  app.py                     FastAPI app: `uvicorn src.app:app`
  config.py                  file paths (cache, trusted-sites config)
  exceptions.py              domain errors (`DomainNotFoundError`)
  controller/
    page_research_controller.py      HTTP endpoints: validate, call the service, map errors to status codes
  dto/
    page_research_dto.py             request / response models (pydantic)
  services/
    page_research_service.py         the pipeline: parallel queries, filtering, ranking, fallback
    relevance_service.py     word lists, topic patterns and the relevance check (no network)
    domain_service.py        URL helpers, company-domain detection and its cache
    search_service.py        ddgs wrapper: `search`, `search_retry`, `BACKEND`
  utils/
    logging_utils.py         coloured stderr logger (`--log-level` / `SEARCH_LOG_LEVEL`, `NO_COLOR=1`)
config/research_domains.json    trusted research sites for the fallback, and `fallback_min`
config/social_domains.json      discussion sites for `search_by: social_domain`
data/domain_cache.json       auto-created company -> domain cache (git-ignored)
tests/                       unit tests (filters, URL helpers, API)
.vscode/                     interpreter setting, debug configs, extension recommendations
requirements.txt             runtime: ddgs, fastapi, uvicorn
requirements-dev.txt         runtime plus debugpy and httpx (for API tests)
docs/FUTURE_ENHANCEMENTS.md  ideas noted for later, not scheduled
```

Run the tests with:

```powershell
.venv\Scripts\python -m unittest discover -s tests -t .
```

# Link filtering

How the tool decides which search results to keep. Every result goes through three
checks before it is counted or ranked. The code is in `collect()` in
[src/services/page_research_service.py](src/services/page_research_service.py).

| # | Check | Drops |
|---|---|---|
| 1 | Domain | Links outside the company's official domain |
| 2 | Noise words | Terms, privacy, careers, pricing, store listings, PDFs, `.ppt`, `.zip`, Redbooks |
| 3 | Topic relevance | Pages that are not about the topic (home pages, culture pages, ...) |

This document covers check 3, the relevance filter. Checks 1 and 2 are simple URL tests:
`belongs_to()` and the `NOISE_WORDS` list.

## Relevance filter

For each search result, it checks whether the topic's words appear in the result's text.
It has two parts, `topic_terms()` and `is_relevant()`.

### 1. `topic_terms(topic)` turns the topic into word patterns

For `"Asymptotic complexity analysis"`:

1. Lowercase it and split it into words: `asymptotic`, `complexity`, `analysis`.
2. Drop grammar words such as "the", "of", "what" and "how" (`STOPWORDS`), and
   presentation words such as "techniques", "methods", "basics", "overview", "foundations"
   (`FILLER_WORDS`). Otherwise `Array traversal techniques` would accept "Tree Traversal
   Techniques" on `traversal` + `techniques` alone, and `Sliding window foundations` would
   accept "Windows Presentation Foundation". If a topic is *only* filler words, they are kept.
   Whitespace and newlines in the company or topic are collapsed before searching.
3. Build one regex per word:
   - **Words of 4+ letters** match on their first 6 letters at a word start. `complexity`
     becomes `complex`, so it also matches "complex" and "complexities".
   - **Words of 3 or fewer letters** (`AI`, `C++`) must match as a whole word. This stops
     `AI` from matching "said" or "main".

### 2. `is_relevant(terms, title, url, snippet)` counts how many terms appear

1. It joins the result's title, URL and snippet into one lowercase string. It turns `-`,
   `_` and `/` into spaces, so `machine-learning` in a URL still matches "machine learning".
2. It counts how many of the topic's terms appear in that string.
3. It compares the count to a threshold:

| Topic length | Words that must match |
|---|---|
| 1-2 words | All of them |
| 3+ words | At least 60%, rounded up (for `asymptotic complexity analysis`, 2 of 3) |

### Where it runs

The filter runs after the domain and noise-word checks and **before** a result is counted or
ranked. An off-topic page therefore cannot gain rank by appearing in several of the six
queries.

For **trusted research sites** the snippet is ignored and only the title and URL are checked.
Tutorial sites mention neighbouring topics in passing ("unlike arrays, trees offer multiple
ways to traverse"), which would let a tree-traversal page pass for array traversal.

The initials alias (`AI`, `ML`) is matched **uppercase only**, so a two-letter alias like
`AT` (array traversal) doesn't match the word "at".

If every result is dropped, the CLI prints:

```
No pages about '<topic>' found on <domain>.
```

### Example

Topic: `Asymptotic complexity analysis`

| Result | Terms matched | Needed | Outcome |
|---|---|---|---|
| "Life at Akuna - Akuna Capital" | 0 of 3 | 2 | dropped |
| "Home \| Akuna Capital" | 0 of 3 | 2 | dropped |
| "Time complexity and asymptotic analysis" | 3 of 3 | 2 | kept |

## Limits

- **Word matching only.** It does not understand meaning. A page about "Big-O notation" is
  dropped for "asymptotic complexity" because none of the words match.
- **Same words, different meaning.** `Sliding window` also matches "Sliding Window Protocol"
  (networking) and "Sliding Window Attention" (ML), and `HashMap` matches IBM product docs
  such as "HashMap script operations". The words are right, the sense is not, and a word
  filter cannot tell them apart.
- **Prefix quirk.** Because `complexity` matches on `complex`, a page about "complex numbers"
  could pass on that word alone, if the other words also matched.
- **Strict by design.** It prefers returning nothing to returning noise. A niche topic on a
  non-educational site (for example, a trading firm's site) often has no matching pages, so
  "nothing found" is usually correct.

## Tuning

| To change | Edit in `src/services/relevance_service.py` |
|---|---|
| Ignored grammar words | `STOPWORDS` |
| Ignored presentation words ("techniques", "basics"...) | `FILLER_WORDS` |
| How many topic words must match | the `need = ...` line in `is_relevant()` |
| How much of a long word is matched | `w[:6]` in `topic_terms()` |
| Short-word cutoff (whole-word matching) | `len(w) <= 3` in `topic_terms()` |
| Pages dropped as noise | `NOISE_WORDS` |
