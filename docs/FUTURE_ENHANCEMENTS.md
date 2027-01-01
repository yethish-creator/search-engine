# Future enhancements

Ideas noted for later. Not scheduled.

## Check page content before keeping a link

**Problem.** The relevance filter only reads titles, URLs and search snippets. Some wrong-sense
pages pass because their title or URL contains the topic words, for example
"Sliding window foundations" matching IBM Streams "Sliding windows" and TCP flow-control
pages ("sliding window" in a networking sense).

**Idea.** Fetch each kept result and check its body text for the topic terms, as a
final filter.

**Findings so far (test run, not implemented):**
- Fetching works for some pages. The AI guide pages returned full text.
- IBM docs pages (`ibm.com/docs/...`) returned a ~5.8 KB HTML shell with none of the
  page text, so the body check could not be verified on the wrong-sense pages.
- A body check adds one HTTP request per result and slows each run.
- It would fail on pages that block bots or need JavaScript to render.

**Open questions before building:**
- Does a body check actually separate the wrong-sense pages? Needs a page that renders
  its text.
- Should it run only on links that pass the title/URL check, to limit the extra requests?
- What to do when a page can't be fetched: keep it, or drop it?
