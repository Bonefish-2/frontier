"""Read X posts from three sources: posts that feeds cite, a local export, or one paid search page.

Cited posts are free and need no account. They are read through X's public embed API, which returns
the author and text of a known post but cannot list an account's posts.
See https://docs.x.com/x-for-websites/oembed-api

The paid connector is capped at 25 posts across up to 20 handles.

The caller supplies an app bearer token and an aware current timestamp.
No retries, pagination or redirects. See https://docs.x.com/x-api/posts/search-recent-posts
"""

import html
import http.client
import json
import re
from contextlib import closing
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode


def _valid_handles(handles):
    return isinstance(handles, list) and bool(handles) and all(
        isinstance(h, str) and re.fullmatch(r"@?[A-Za-z0-9_]{1,15}", h) for h in handles
    )


def collect_x(handles: list[str], token: str, now: datetime, hours: int = 24) -> tuple[list[dict], dict]:
    status = {"name": "X", "category": "X", "count": 0, "error": None}
    if not _valid_handles(handles) or len(handles) > 20:
        return [], {**status, "error": "Choose 1–20 valid X handles."}
    if not isinstance(token, str) or not re.fullmatch(r"[!-~]+", token):
        return [], {**status, "error": "An X bearer token is required."}
    names = [name.removeprefix("@") for name in handles]
    # Recent Search refuses a start more than seven days back, so stay an hour inside that.
    start = now.astimezone(timezone.utc) - timedelta(hours=min(hours, 167))
    authors = " OR ".join(f"from:{name}" for name in names)
    params = urlencode({
        "query": f"({authors}) -is:retweet -is:reply",
        "start_time": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "max_results": 25,
        "tweet.fields": "author_id,created_at",
        "expansions": "author_id",
        "user.fields": "username",
    })
    try:
        with closing(http.client.HTTPSConnection("api.x.com", timeout=10)) as client:
            client.request("GET", f"/2/tweets/search/recent?{params}",
                           headers={"Authorization": f"Bearer {token}"})
            response = client.getresponse()
            if response.status != 200:
                return [], {**status, "error": f"X search failed (HTTP {response.status})."}
            result = json.loads(response.read(1_000_000))
        if not result.get("errors") and result.get("meta", {}).get("result_count") == 0:
            return [], status
        stories = _stories(result, {n.lower() for n in names}, start, now)
        status["count"] = len(stories)
        if len(result["data"]) >= 25 and result.get("meta", {}).get("next_token"):
            status["note"] = "Read the newest 25 posts only. Older ones in this window were left out."
        return stories, status
    except (OSError, http.client.HTTPException):
        return [], {**status, "error": "Could not reach X search."}
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError):
        return [], {**status, "error": "Invalid X search response."}


def _stories(result, allowed, start, now):
    users = {u["id"]: u["username"] for u in result["includes"]["users"]}
    stories = []
    for post in result["data"][:25]:
        author = users.get(post["author_id"], "")
        if author.lower() not in allowed or not re.fullmatch(r"[0-9]+", post["id"]):
            continue
        date = datetime.fromisoformat(post["created_at"].replace("Z", "+00:00"))
        if not start <= date <= now:
            continue
        text = " ".join(post["text"].split())
        if not text:
            continue
        stories.append(_story(author, post["id"], text, date))
    return stories


def _story(author, post_id, text, date):
    title, summary = text, ""
    if len(text) > 110:
        end = re.search(r"(?<=.{19}[.!?]) ", text[:111])
        cut = end.start() if end else max(0, text.rfind(" ", 0, 110)) or 110
        title, summary = text[:cut], text[cut:].lstrip()[:300]
    return {
        "title": title, "summary": summary,
        "url": f"https://x.com/{author}/status/{post_id}",
        "source": f"@{author}", "published": date.astimezone(timezone.utc).isoformat(),
        "category": "X",
    }


def import_x(data: dict, handles: list[str], now: datetime = None, hours: int = 24) -> tuple[list[dict], dict]:
    """Normalize a locally supplied Agent Reach export. Never fetch its links.

    With `now`, keep only posts from the last `hours` hours. The status note names silent accounts.
    """
    status = {"name": "X", "category": "X", "count": 0, "error": None}
    if not _valid_handles(handles):
        return [], {**status, "error": "Choose valid X handles."}
    if not (isinstance(data, dict) and data.get("ok") is True
            and isinstance(data.get("items"), list)):
        return [], {**status, "error": "Invalid or failed X export."}
    allowed = {h.removeprefix("@").lower() for h in handles}
    stories = {}
    for item in data["items"]:
        try:
            match = re.fullmatch(
                r"https://(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/([0-9]{1,19})/?(?:[?#].*)?",
                item["url"],
            )
            if not match or match[1].lower() not in allowed:
                continue
            date = _made(match[2]) or datetime.fromisoformat(item["published_at"].replace("Z", "+00:00"))
            text = " ".join(item["text"].split())
            if not text or date.tzinfo is None:
                continue
            if now is None or now - timedelta(hours=hours) < date <= now:
                stories.setdefault(match[2], _story(*match.groups(), text, date))
        except (TypeError, KeyError, ValueError, AttributeError, OverflowError):
            continue
    stories = list(stories.values())
    silent = _silent(handles, stories)
    note = {"note": f"No recent post imported for {silent}. They may have posted."} if silent else {}
    return stories, {**status, "count": len(stories), **note}


def _silent(handles, stories):
    """Name the watched accounts that have no story, or return an empty string."""
    seen = {story["source"].lower() for story in stories}
    names = [name for name in ("@" + h.removeprefix("@") for h in handles) if name.lower() not in seen]
    return ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")


_CITED = re.compile(rb"https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/([0-9]{1,19})(?![0-9])")
_MAX_CITED = 50


def collect_cited(pages, handles, now, hours=24, cache=None):
    """Read recent watchlist posts that the given feed documents (bytes) link to.

    An account no feed mentions is reported in the status note: its silence proves nothing.
    `cache` is an optional path that keeps posts already read between runs.
    """
    status = {"name": "X", "category": "X", "count": 0, "error": None}
    if not _valid_handles(handles):
        return [], {**status, "error": "Choose valid X handles."}
    if not pages:
        return [], {**status, "error": "No feed was available to search for X posts."}
    allowed = {h.removeprefix("@").lower() for h in handles}
    links = {}
    for page in pages:
        for name, post_id in _CITED.findall(page):
            made = _made(post_id)
            if name.decode().lower() in allowed and made and now - timedelta(hours=hours) < made <= now:
                links[post_id.decode()] = name.decode()
    newest = sorted(links, key=int, reverse=True)[:_MAX_CITED]
    known = _load(cache)
    posts, failures = {i: known[i] for i in newest if i in known}, 0
    wanted = [i for i in newest if i not in known]
    if wanted:
        with closing(http.client.HTTPSConnection("publish.x.com", timeout=10)) as client:
            for post_id in wanted:
                try:
                    posts[post_id] = _embedded(client, links[post_id], post_id)
                except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
                    client.close()
                    failures += 1
                    if failures == 3:
                        break
    _save(cache, posts)
    stories = [_story(post["author"], post_id, post["text"], _made(post_id))
               for post_id, post in posts.items() if post["author"].lower() in allowed and post["text"]]
    if failures and not posts:
        return [], {**status, "error": "Could not read posts from X's embed service."}
    unread = len(links) - len(posts)
    notes = [f"{unread} cited post{'s' * (unread > 1)} could not be read."] if unread else []
    silent = _silent(handles, stories)
    if silent:
        notes.append(f"No cited post found for {silent}. They may have posted.")
    return stories, {**status, "count": len(stories), **({"note": " ".join(notes)} if notes else {})}


def _made(post_id):
    """When a post was created, which its ID records. None for IDs from before November 2010."""
    if int(post_id) < 30_000_000_000:
        return None
    return datetime.fromtimestamp(((int(post_id) >> 22) + 1288834974657) // 1000, timezone.utc)


def _embedded(client, name, post_id):
    """The real author and plain text of a post. The text is empty for posts a brief should skip."""
    query = urlencode({"url": f"https://x.com/{name}/status/{post_id}",
                       "omit_script": 1, "dnt": "true", "hide_thread": 1})
    client.request("GET", f"/oembed?{query}")
    response = client.getresponse()
    body = response.read(200_000)
    if response.status == 404:
        return {"author": name, "text": ""}  # deleted
    if response.status != 200:
        raise ValueError("Embed service refused the request")
    post = json.loads(body)
    text = re.search(r"(?s)<p[^>]*>(.*?)</p>", post["html"])[1]
    text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", " ", text)))
    text = " ".join(re.sub(r"(?:https?://t\.co|pic\.(?:twitter|x)\.com)/\w+", "", text).split())
    reply = 'data-conversation="none"' in post["html"].split(">", 1)[0]
    if reply or text.startswith("RT @"):
        text = ""
    return {"author": post["author_url"].rsplit("/", 1)[-1], "text": text}


def _load(cache):
    try:
        posts = json.loads(cache.read_text(encoding="utf-8"))
        return {i: p for i, p in posts.items() if isinstance(p["author"], str) and isinstance(p["text"], str)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _save(cache, posts):
    if cache and posts:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(posts), encoding="utf-8")
        except OSError:
            pass  # The cache only saves requests.
