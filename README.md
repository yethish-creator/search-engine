# search-engine

A small command-line tool that finds **official study material** (tutorials, courses,
learning paths, explainers) for a topic on any company's website, using the
[`ddgs`](https://github.com/deedy5/ddgs) metasearch library. No API key is needed.

```
$ python search.py study IBM "artificial intelligence"

# artificial intelligence study material from IBM (ibm.com)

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
.venv\Scripts\python -m pip install -r requirements.txt        # runtime only
.venv\Scripts\python -m pip install -r requirements-dev.txt    # + debugpy for debugging
```

On macOS/Linux use `.venv/bin/python` instead of `.venv\Scripts\python`.

## Usage

```powershell
.venv\Scripts\python search.py study <company> <topic> [--limit N] [--domain example.com] [--json]
```

| Argument | Meaning |
|---|---|
| `company` | Company name, e.g. `IBM`, `Google`, `Cisco`. Used to detect the official website. |
| `topic` | What to study, e.g. `"machine learning"`. |
| `--limit N` | How many links to print (default 10). |
| `--domain` | Skip auto-detection and search this site, e.g. `--domain cisco.com`. |
| `--json` | Print JSON (`company`, `domain`, `topic`, `official[]`) instead of text. |

Any other arguments run a plain web search and print the raw ddgs results as JSON:

```powershell
.venv\Scripts\python search.py python ddgs library
```

The tool only returns links from the company's own domain. It does **not** return
interview questions; companies don't publish them, and third-party interview sites were
deliberately left out.

## How it works

`study_materials()` in [search.py](search.py) runs these steps:

1. **Find the official domain** (`find_company_domain`). It searches `"<company> official
   website"` for 5 results and keeps results whose hostname contains the company name. It
   reduces them to root domains and picks the most common one. A `<company>.<tld>` domain
   wins ties, so Google resolves to `google.com` rather than `about.google`.
2. **Cache the domain** (`cached_domain`). The result is saved in `.domain_cache.json`, so
   each company is looked up once. Delete that file to force a fresh lookup, for example
   after a wrong detection.
3. **Run six queries in parallel**, each restricted with `site:<domain>`:
   `{topic}`, `{topic} tutorial`, `{topic} course`, `{topic} learning path`,
   `{topic} documentation guide`, `what is {topic}`. A single phrasing misses material
   that another surfaces.
4. **Filter.** Results are dropped if they are outside the domain or match
   `NOISE_WORDS`: terms, privacy, careers, pricing, store listings, PDFs, `.ppt`, `.zip`
   and Redbooks.
5. **Rank.** Pages are ordered by how many of the six queries returned them. A page found by
   several phrasings is probably a real study page. Ties are broken by learning keywords
   (`learn`, `tutorial`, `course`, `training`, `guide`, ...) in the URL or title.

Nothing in the code is specific to one company. To improve results, edit
`LEARNING_INTENTS`, `LEARNING_WORDS` or `NOISE_WORDS` in `search.py`.

## Speed

A full run takes about **2-4 seconds**. The same pipeline took about 30 seconds before the
changes below.

- **Search backend (`BACKEND = "yahoo,bing"`).** ddgs defaults to `backend="auto"`, which
  queries many engines and waits on the slow or failing ones. Measured on one query:
  `auto` about 11s, `yahoo` about 1.8s, `bing` about 9s, `google` about 11s. Brave, Mojeek,
  DuckDuckGo and Startpage failed from this machine. For a full run, `auto` took about
  30s and `yahoo,bing` took about 2s. Engine availability can change, so re-time it if
  speed drops.
- **Parallel queries.** The six queries run in a thread pool, so total time is the slowest
  query rather than the sum.
- **Domain cache.** Only the first lookup for a company costs the extra search.
- **Retries.** The study queries use `tries=1` for speed. That is fastest, but ddgs
  intermittently returns "No results found", so a query can fail on a given run. The other
  queries usually cover it, though in testing a run occasionally dropped to 7 links.
  Setting `tries=2` in `study_materials()` kept every test run at 10 links, at about 2-4s.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Could not detect <company>'s website; pass --domain.` | Detection found no domain containing the company name, or the lookup failed. Re-run, or pass `--domain`. |
| `[skip] '<query>': No results found.` on stderr | ddgs failed that query. Harmless if you still get your links. Raise `tries` if it happens often. |
| Wrong domain detected | Run with `--domain`, then delete the company's entry in `.domain_cache.json`. |
| Fewer than 10 links | Several queries failed, or the topic has little content on that site. Re-run or raise `tries`. |
| Everything slow or failing | Engines may be rate-limiting you. Try `BACKEND = "auto"` and re-time it. |
| Garbled characters on Windows | The script sets stdout to UTF-8. When piping, also set `PYTHONUTF8=1`. |
| A title looks like several titles joined | That is how the search engine returned it. The URL is still correct. |

## Debugging in VS Code

The `.vscode/` folder is set up for debugging:

- `settings.json` points VS Code at `.venv\Scripts\python.exe`.
- `launch.json` has one config, **"Study: prompt for company + topic"**. It asks for a
  company and topic, then runs `search.py study`. It passes `-Xfrozen_modules=off` so
  breakpoints are reliable on Python 3.11+.
- `extensions.json` recommends the Python and debugpy extensions.

To debug: install the recommended extensions, set a breakpoint in `search.py`, press **F5**,
and enter a company and topic. The bottom-right interpreter should show `.venv`.

## Files

| File | Purpose |
|---|---|
| `search.py` | The whole tool: search helpers, domain detection, ranking and CLI. |
| `requirements.txt` | Runtime dependency (`ddgs==9.16.1`). |
| `requirements-dev.txt` | Runtime plus `debugpy`. |
| `.domain_cache.json` | Auto-created cache of company to domain. Git-ignored. |
| `.vscode/` | Interpreter setting, debug config and extension recommendations. |
| `.gitignore` | Ignores `.venv/`, `.env`, `__pycache__/` and `.domain_cache.json`. |
