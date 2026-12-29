"""Read RSS and Atom into plain-text articles."""

import xml.etree.ElementTree as ET
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from time import monotonic
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _Excerpt(HTMLParser):
    BLOCKS = {"p", "br", "li", "div", "section", "blockquote", "h1", "h2", "h3", "tr"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden = True
        if tag in self.BLOCKS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = False
        if tag in self.BLOCKS:
            self.parts.append(" ")

    def handle_data(self, text):
        if not self.hidden:
            self.parts.append(text)


def _text(item, *fields, limit=900):
    for field in fields:
        element = item.find("{*}" + field)
        if element is None:
            continue
        parser = _Excerpt()
        try:
            parser.feed(" ".join(element.itertext())[:65536])
            parser.close()
        except (AssertionError, NotImplementedError, ValueError):
            # HTMLParser raises on malformed declarations in some versions.
            continue
        text = " ".join("".join(parser.parts).split())
        if len(text) > limit:
            return text[:limit - 1].rstrip() + "…"
        if text:
            return text
    return ""


def _article_url(base, link):
    link = (link or "").strip()
    if not link or link.startswith("#") or "\\" in link or any(c.isspace() for c in link):
        raise ValueError("Invalid link")
    raw = urlsplit(link)
    if raw.scheme and not raw.hostname:
        raise ValueError("Invalid link")
    url = urljoin(base, link)
    parsed = urlsplit(url)
    if (len(url) > 8192 or parsed.scheme not in ("http", "https") or not parsed.hostname
            or parsed.username is not None or parsed.port == 0):
        raise ValueError("Invalid web address")
    return url


def _timestamp(date):
    try:
        published = datetime.fromisoformat(date.replace("Z", "+00:00"))
    except ValueError:
        published = parsedate_to_datetime(date)
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    return published.astimezone(timezone.utc).isoformat()


class _FeedTree(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError("DTDs are not allowed in feeds")


def parse_feed(data: bytes, source: dict) -> list:
    """Return dated articles. Skip bad entries and reject invalid documents."""
    articles = []
    try:
        root = ET.fromstring(data, parser=ET.XMLParser(target=_FeedTree()))
    except (ET.ParseError, LookupError) as exc:
        raise ValueError("Invalid XML feed") from exc
    atom = root.tag.split("}")[-1] == "feed"
    if not atom and (root.tag.split("}")[-1] != "rss" or root.find("{*}channel") is None):
        raise ValueError("Expected RSS or Atom")
    for item in root.findall("{*}entry" if atom else "./{*}channel/{*}item"):
        if atom:
            link = next((el.get("href") for el in item.findall("{*}link")
                         if el.get("rel", "alternate") == "alternate"), None)
        else:
            link = item.findtext("{*}link")
        title = _text(item, "title", limit=300)
        if not title:
            continue
        try:
            url = _article_url(source["url"], link)
            published = _timestamp(_text(item, "pubDate", "published", "updated", "date"))
        except (TypeError, ValueError, OverflowError):
            continue
        articles.append({
            "title": title,
            "summary": _text(item, "description", "summary", "encoded", "content"),
            "url": url,
            "published": published,
            "source": source["name"],
            "category": source["category"],
        })
    return articles


class _SourceError(Exception):
    """A fixed message safe to display without exposing the configured URL."""


def _check_source(url):
    # Local, editor-maintained catalog only. This is not a DNS sandbox.
    address = urlsplit(url)
    host = address.hostname or ""
    if (address.scheme != "https" or address.username is not None
            or address.port not in (443, None)
            or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host)
            or host.endswith((".local", ".localhost", ".internal"))):
        raise _SourceError("Invalid source URL")


class _Redirects(HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_source(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url):
    _check_source(url)
    request = Request(url, headers={"User-Agent": "Frontier/1.0 RSS reader"})
    data = bytearray()
    deadline = monotonic() + 15
    with build_opener(_Redirects()).open(request, timeout=10) as response:
        while chunk := response.read1(65536):
            if monotonic() > deadline:
                raise _SourceError("Timed out")
            data.extend(chunk)
            if len(data) > 8 * 1024 * 1024:
                raise _SourceError("Feed too large")
    return bytes(data)


def _read(source, pages):
    status = {"name": source["name"], "category": source["category"],
              "count": 0, "error": None}
    try:
        page = _download(source["url"])
        articles = parse_feed(page, source)
        pages.append(page)
        status["count"] = len(articles)
        return articles, status
    except _SourceError as exc:
        status["error"] = str(exc)
    except ValueError:
        status["error"] = "Invalid feed"
    except Exception:
        # A failed publisher must never abort the edition or expose a URL token.
        status["error"] = "Source unavailable"
    return [], status


def collect(sources, pages=None):
    """Fetch concurrently and retain catalog order, including failed publishers.

    Pass a list as `pages` to also receive each readable feed document as bytes.
    """
    pages = [] if pages is None else pages
    articles, statuses = [], []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for batch, status in pool.map(lambda source: _read(source, pages), sources):
            articles.extend(batch)
            statuses.append(status)
    return articles, statuses
