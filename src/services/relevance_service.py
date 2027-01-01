"""Decides which results are learning material about the topic: word lists, topic
patterns and the relevance check. Pure functions, no network."""

import math
import re

# Phrasings that surface learning content on most company sites.
LEARNING_INTENTS = [
    "{topic}",
    "{topic} tutorial",
    "{topic} course",
    "{topic} learning path",
    "{topic} documentation guide",
    "what is {topic}",
]

# Words that tend to appear in URLs/titles of learning material, on any site.
LEARNING_WORDS = (
    "learn", "tutorial", "course", "training", "guide", "docs", "documentation",
    "academy", "certification", "what-is", "what is", "introduction", "getting-started",
    "fundamentals", "basics", "overview",
    "/topics/", "/think/", "/articles/",
)

# Pages that are almost never learning material.
NOISE_WORDS = ("terms", "privacy", "legal", "careers", "/jobs", "cookie", "login", "signin", "pricing",
               "licensing", "/dp/", "/gp/product",
               ".pdf", ".ppt", ".zip", "/redbooks", "redbooks.",
               # news, media, student-only gates and internal/test hosts
               "newsroom", "mediacenter", "/press", "/downloads/", "teleport.", "/tuition")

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


def build_queries(topic: str, domain: str) -> list[str]:
    return [f"site:{domain} " + t.format(topic=topic) for t in LEARNING_INTENTS]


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


def in_headline(terms: list[re.Pattern], title: str, url: str,
                alias: re.Pattern | None = None) -> bool:
    """True if the title or URL itself mentions the topic (any term, or its initials).
    Snippets of long pages mention topics in passing, so a snippet alone isn't enough."""
    if alias and alias.search(f"{title} {url}"):
        return True
    text = f"{title} {url}".lower().replace("-", " ").replace("_", " ").replace("/", " ")
    return any(t.search(text) for t in terms)


def learning_score(url: str, title: str) -> int:
    text = (url + " " + title).lower()
    return sum(w in text for w in LEARNING_WORDS)
