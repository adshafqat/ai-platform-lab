#!/usr/bin/env python3
"""
A small research agent — Adeel's first agent.

What this is
------------
A command-line agent that takes a topic, searches the web for it,
reads 3-5 pages, and saves a short summary with sources.

    python research_agent.py "agentic AI frameworks"

How it works — the ReAct loop
-----------------------------
The agent repeats this loop, at most 10 steps:

    THINK  -> decide what to do next
    ACT    -> call one tool
    OBSERVE -> read what the tool returned, then think again

It stops when it has read enough sources and saved a note, or when
it runs out of steps. Every step is printed, so you can watch the
loop happen.

A note on "thinking": in this first version the THINK step is a small
set of rules in plain Python (search first, then read the best
results, then summarise). It is NOT an LLM deciding. That is
deliberate — it makes the loop easy to see and to learn from.
The optional LLM mode (see below) only writes the final summary;
the loop itself stays rule-based.

Tools
-----
1. web_search(query) — search Bing RSS (free, no API key), with
   DuckDuckGo HTML as a fallback.
2. read_page(url)    — fetch a page and extract readable text.
3. save_note(text)   — save the final summary as a Markdown note.

Summarising
-----------
By default there is NO LLM and NO API key. The summary is made
locally by an extractive summariser: it scores sentences from the
pages you read and picks the most relevant ones.

Optional LLM mode: if the environment variable OPENAI_API_KEY is set,
the agent will try to use the OpenAI API (model gpt-4o-mini) to write
the final summary instead. If that call fails for any reason, it
falls back to the local summariser. Never put your key in this file.
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

MAX_STEPS = 10            # hard stop so the agent can never loop forever
TARGET_SOURCES = 3        # how many pages we aim to read (3-5)
MAX_SOURCES_TO_TRY = 5    # how many search results we will try, at most
REQUEST_TIMEOUT = 15      # seconds for any one web request
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

# Words we ignore when scoring sentences for the summary.
STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "for",
    "with", "is", "are", "was", "were", "be", "been", "it", "its", "this",
    "that", "these", "those", "as", "at", "by", "from", "we", "you", "they",
    "he", "she", "i", "can", "will", "would", "should", "has", "have",
    "had", "not", "no", "do", "does", "did", "so", "if", "then", "than",
    "when", "which", "who", "whom", "what", "how", "about", "into", "over",
    "under", "between", "more", "most", "also", "other", "some", "any",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def slugify(text: str) -> str:
    """Turn a topic into a safe filename part, e.g. 'agentic AI' -> 'agentic-ai'."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "research"


def split_sentences(text: str) -> list[str]:
    """Split text into sentences, keeping them reasonably clean."""
    text = re.sub(r"\s+", " ", text).strip()
    parts = re.split(r"(?<=[.!?])\s+", text)
    sentences = []
    for part in parts:
        part = part.strip()
        # Keep only real sentences: long enough, several words, ending
        # in proper punctuation, and no navigation / boilerplate junk.
        if not (40 <= len(part) <= 400):
            continue
        if not part.endswith((".", '."')):
            continue
        if len(part.split()) < 8:
            continue
        if "|" in part or "·" in part:
            continue
        lowered = part.lower()
        if any(
            junk in lowered
            for junk in (
                "skip to", "sign in", "log in", "open menu", "cookie",
                "subscribe", "domain is for sale", "all rights reserved",
                "follow us", "share this",
            )
        ):
            continue
        sentences.append(part)
    return sentences


# ---------------------------------------------------------------------------
# Tool 1: web_search
# ---------------------------------------------------------------------------

def web_search(query: str, max_results: int = 8) -> list[dict]:
    """Search the web, no API key needed.

    Tries Bing's RSS results first (clean titles, real URLs, easy to
    parse with the standard library), then DuckDuckGo's HTML endpoint
    as a fallback. Returns a list of
    {"title": ..., "url": ..., "snippet": ...}.

    Note for learners: free search pages sometimes block automated
    requests (DuckDuckGo showed us a bot challenge in this VM, and
    other engines do the same). That is why we try more than one
    source instead of trusting a single one.
    """
    headers = {"User-Agent": USER_AGENT}

    # 1. Bing RSS — https://www.bing.com/search?q=...&format=rss
    try:
        url = ("https://www.bing.com/search?q="
               + urllib.parse.quote_plus(query) + "&format=rss")
        resp = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 200 and resp.text.strip():
            results = _parse_bing_rss(resp.text)
            if results:
                return results[:max_results]
    except requests.RequestException:
        pass

    # 2. DuckDuckGo HTML — https://html.duckduckgo.com/html/?q=...
    endpoints = [
        "https://html.duckduckgo.com/html/?q={q}",
        "https://lite.duckduckgo.com/lite/?q={q}",
    ]
    for endpoint in endpoints:
        try:
            url = endpoint.format(q=urllib.parse.quote_plus(query))
            resp = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
            if resp.status_code != 200 or not resp.text.strip():
                continue
            results = _parse_duckduckgo(resp.text)
            if results:
                return results[:max_results]
        except requests.RequestException:
            continue
    return []


def _parse_bing_rss(feed_xml: str) -> list[dict]:
    """Pull results out of a Bing RSS feed (<item><title>/<link>)."""
    import xml.etree.ElementTree as ET

    results: list[dict] = []
    try:
        root = ET.fromstring(feed_xml)
    except ET.ParseError:
        return results
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        url = (item.findtext("link") or "").strip()
        snippet = re.sub(
            r"<[^>]+>", "", item.findtext("description") or ""
        ).strip()
        if title and url.startswith("http"):
            results.append({"title": title, "url": url, "snippet": snippet})
    return results


def _parse_duckduckgo(page_html: str) -> list[dict]:
    """Pull result links out of a DuckDuckGo results page.

    We use a small regex instead of an extra library, so the project
    needs no dependency beyond `requests`.
    """
    results: list[dict] = []
    seen: set[str] = set()
    # Each result looks like: <a class="result__a" href="URL">Title</a>
    for match in re.finditer(
        r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
        page_html,
        re.DOTALL,
    ):
        raw_url = html.unescape(match.group(1))
        title = re.sub(r"<[^>]+>", "", html.unescape(match.group(2))).strip()
        if not title or not raw_url.startswith("http"):
            continue
        # DuckDuckGo sometimes wraps links in a redirect: ?uddg=<real url>
        parsed = urllib.parse.urlparse(raw_url)
        query = urllib.parse.parse_qs(parsed.query)
        if "uddg" in query:
            raw_url = query["uddg"][0]
        if raw_url in seen:
            continue
        seen.add(raw_url)
        results.append({"title": title, "url": raw_url, "snippet": ""})
    return results


# ---------------------------------------------------------------------------
# Tool 2: read_page
# ---------------------------------------------------------------------------

class _TextExtractor(HTMLParser):
    """A tiny HTML -> text extractor using only the standard library.

    It drops <script> and <style> content, and only keeps text inside
    real content tags (<p>, <li>, headings, <blockquote>). That keeps
    navigation menus, cookie banners and "Sign in" links out of the
    text the agent reads — otherwise those end up in the summary.
    """

    CONTENT_TAGS = ("p", "li", "h1", "h2", "h3", "blockquote")

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = False
        self._content_depth = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("script", "style", "noscript", "header", "footer", "nav"):
            self._skip = True
        if tag in self.CONTENT_TAGS:
            self._content_depth += 1
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript", "header", "footer", "nav"):
            self._skip = False
        if tag in self.CONTENT_TAGS and self._content_depth > 0:
            self._content_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip and self._content_depth > 0:
            self.parts.append(data)


def read_page(url: str, max_chars: int = 6000) -> str:
    """Fetch a page and return its readable text (truncated).

    Returns "" if the page cannot be fetched or has no readable text.
    """
    try:
        resp = requests.get(
            url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT
        )
        if resp.status_code != 200:
            return ""
        parser = _TextExtractor()
        parser.feed(resp.text)
        text = html.unescape(" ".join(parser.parts))
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n", text).strip()
        return text[:max_chars]
    except requests.RequestException:
        return ""


# ---------------------------------------------------------------------------
# Local summariser (default — no LLM, no key)
# ---------------------------------------------------------------------------

def local_summarise(topic: str, sources: list[dict]) -> str:
    """Make a short summary by picking the best sentences we read.

    "Extractive" means we reuse sentences from the sources themselves,
    instead of writing new ones. Each sentence is scored by how many
    topic words it contains, with a small bonus for early sentences
    (they are often the most general ones).
    """
    topic_words = {
        w for w in re.findall(r"[a-z0-9]+", topic.lower()) if w not in STOPWORDS
    }
    scored: list[tuple[float, int, str]] = []
    order = 0
    for source in sources:
        for sentence in split_sentences(source["text"]):
            words = set(re.findall(r"[a-z0-9]+", sentence.lower()))
            overlap = len(words & topic_words)
            if overlap == 0:
                continue
            # Bonus for sentences near the start of a page.
            score = overlap + max(0, 1.0 - order / 100.0)
            scored.append((score, order, sentence))
            order += 1

    scored.sort(key=lambda item: (-item[0], item[1]))
    picked: list[str] = []
    seen: set[str] = set()
    for _score, _order, sentence in scored:
        key = sentence.lower()[:80]
        if key in seen:
            continue
        seen.add(key)
        picked.append(sentence)
        if len(picked) >= 7:
            break

    if not picked:
        return f"I read {len(sources)} source(s) about '{topic}', but could not extract a clear summary from them."

    lines = [f"## Summary: {topic}", ""]
    for sentence in picked:
        lines.append(f"- {sentence}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Optional LLM mode (off by default — only if OPENAI_API_KEY is set)
# ---------------------------------------------------------------------------

def llm_summarise(topic: str, sources: list[dict]) -> str | None:
    """Try to write the summary with the OpenAI API. Returns None on failure.

    The key is read from the OPENAI_API_KEY environment variable only.
    It is never written to a file. Any failure falls back to the
    local summariser — the agent still finishes without an LLM.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None

    combined = "\n\n".join(
        f"Source: {s['title']} ({s['url']})\n{s['text'][:2000]}" for s in sources
    )
    prompt = (
        f"Write a short, clear summary (5-7 bullet points) about '{topic}' "
        f"based only on the sources below. Keep it simple and factual.\n\n{combined}"
    )
    payload = {
        "model": "gpt-4o-mini",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
    }
    try:
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
        text = data["choices"][0]["message"]["content"].strip()
        return f"## Summary: {topic}\n\n{text}" if text else None
    except Exception as exc:  # any API/network error -> fall back locally
        print(f"  (LLM summary failed ({exc}); falling back to local summary.)")
        return None


# ---------------------------------------------------------------------------
# Tool 3: save_note
# ---------------------------------------------------------------------------

def save_note(topic: str, summary: str, sources: list[dict], notes_dir: Path) -> Path:
    """Save the final summary as a Markdown note, with sources listed."""
    notes_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{date.today().isoformat()}-{slugify(topic)}.md"
    path = notes_dir / filename
    lines = [
        f"# Research: {topic}",
        "",
        f"Date: {date.today().isoformat()}",
        f"Sources read: {len(sources)}",
        "",
        summary,
        "",
        "## Sources",
        "",
    ]
    for source in sources:
        lines.append(f"- [{source['title']}]({source['url']})")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# The agent — the ReAct loop
# ---------------------------------------------------------------------------

@dataclass
class AgentState:
    topic: str
    step: int = 0
    search_results: list[dict] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)  # pages actually read
    tried_urls: set[str] = field(default_factory=set)


def run_agent(topic: str, notes_dir: Path) -> Path:
    """Run the Think -> Act -> Observe loop until the note is saved."""
    state = AgentState(topic=topic)
    print(f"\nResearch agent — topic: {topic!r}")
    print(f"Max steps: {MAX_STEPS} | Target sources: {TARGET_SOURCES}\n")

    while state.step < MAX_STEPS:
        state.step += 1
        step = state.step

        # -- Step 1: search -------------------------------------------------
        if not state.search_results:
            print(f"[Step {step}] THINK: I need sources about {topic!r}. "
                  "I will search the web first.")
            print(f"[Step {step}] ACT: web_search({topic!r})")
            state.search_results = web_search(topic)
            print(f"[Step {step}] OBSERVE: found "
                  f"{len(state.search_results)} result(s).")
            for result in state.search_results[:5]:
                print(f"    - {result['title']} ({result['url']})")
            if not state.search_results:
                print("  No search results. Stopping — nothing to read.")
                break
            continue

        # -- Steps 2+: read pages until we have enough ----------------------
        if len(state.sources) < TARGET_SOURCES:
            next_result = None
            for result in state.search_results:
                if result["url"] not in state.tried_urls:
                    next_result = result
                    break
            if next_result is None:
                print(f"[Step {step}] THINK: I have tried every search "
                      "result. I will summarise what I have.")
            else:
                state.tried_urls.add(next_result["url"])
                print(f"[Step {step}] THINK: I have "
                      f"{len(state.sources)}/{TARGET_SOURCES} source(s). "
                      f"I will read the next one: {next_result['title']}")
                print(f"[Step {step}] ACT: read_page({next_result['url']!r})")
                text = read_page(next_result["url"])
                if text and len(text) > 200:
                    state.sources.append({
                        "title": next_result["title"],
                        "url": next_result["url"],
                        "text": text,
                    })
                    print(f"[Step {step}] OBSERVE: read {len(text)} characters.")
                else:
                    print(f"[Step {step}] OBSERVE: could not read that page "
                          "(empty or blocked). I will try another one.")
                if len(state.tried_urls) >= MAX_SOURCES_TO_TRY and len(state.sources) < TARGET_SOURCES:
                    print(f"[Step {step}] THINK: I have tried "
                          f"{MAX_SOURCES_TO_TRY} pages. I will summarise "
                          "what I have.")
                continue

        # -- Final step: summarise and save --------------------------------
        print(f"[Step {step}] THINK: I have read {len(state.sources)} "
              "source(s). That is enough — I will write the summary and "
              "save it as a note.")
        summary = None
        if os.environ.get("OPENAI_API_KEY"):
            print(f"[Step {step}] ACT: summarise with the LLM "
                  "(OPENAI_API_KEY is set).")
            summary = llm_summarise(topic, state.sources)
        if summary is None:
            print(f"[Step {step}] ACT: summarise locally "
                  "(no LLM — extractive summary).")
            summary = local_summarise(topic, state.sources)

        print(f"[Step {step}] ACT: save_note(...)")
        path = save_note(topic, summary, state.sources, notes_dir)
        print(f"[Step {step}] OBSERVE: note saved to {path}")
        print("\n--- Final summary ---")
        print(summary)
        print(f"\nDone in {state.step} step(s). Note saved: {path}")
        return path

    # Ran out of steps (or search failed) without saving a note.
    print("\nStopped without a finished note — see the steps above for why.")
    raise SystemExit(1)


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print('Usage: python research_agent.py "your topic here"')
        print('Example: python research_agent.py "agentic AI frameworks"')
        return 0 if len(argv) >= 2 else 2
    topic = " ".join(argv[1:])
    notes_dir = Path(__file__).parent / "notes"
    run_agent(topic, notes_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))