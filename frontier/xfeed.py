"""Import local Agent Reach results or read one paid X Recent Search page.

The paid connector is capped at 25 posts across up to 20 handles.

The caller supplies an app bearer token and an aware current timestamp.
No retries, pagination or redirects. See https://docs.x.com/x-api/posts/search-recent-posts
"""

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


def collect_x(handles: list[str], token: str, now: datetime) -> tuple[list[dict], dict]:
    status = {"name": "X", "category": "X", "count": 0, "error": None}
    if not _valid_handles(handles) or len(handles) > 20:
        return [], {**status, "error": "Choose 1–20 valid X handles."}
    if not isinstance(token, str) or not re.fullmatch(r"[!-~]+", token):
        return [], {**status, "error": "An X bearer token is required."}
    names = [name.removeprefix("@") for name in handles]
    start = now.astimezone(timezone.utc) - timedelta(days=1)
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
        return stories, {**status, "count": len(stories)}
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
        end = re.search(r"(?<=[.!?]) ", text[:111])
        cut = end.start() if end else max(0, text.rfind(" ", 0, 110)) or 110
        title, summary = text[:cut], text[cut:].lstrip()[:300]
    return {
        "title": title, "summary": summary,
        "url": f"https://x.com/{author}/status/{post_id}",
        "source": f"@{author}", "published": date.astimezone(timezone.utc).isoformat(),
        "category": "X",
    }


def import_x(data: dict, handles: list[str]) -> tuple[list[dict], dict]:
    """Normalize a locally supplied Agent Reach export. Never fetch its links."""
    status = {"name": "X", "category": "X", "count": 0, "error": None}
    if not _valid_handles(handles):
        return [], {**status, "error": "Choose valid X handles."}
    if not (isinstance(data, dict) and data.get("ok") is True
            and isinstance(data.get("items"), list)):
        return [], {**status, "error": "Invalid or failed X export."}
    allowed = {h.removeprefix("@").lower() for h in handles}
    stories = []
    for item in data["items"]:
        try:
            match = re.fullmatch(
                r"https://(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/([0-9]+)/?(?:[?#].*)?",
                item["url"],
            )
            if not match or match[1].lower() not in allowed:
                continue
            date = datetime.fromisoformat(item["published_at"].replace("Z", "+00:00"))
            text = " ".join(item["text"].split())
            if text and date.tzinfo is not None:
                stories.append(_story(*match.groups(), text, date))
        except (TypeError, KeyError, ValueError, AttributeError, OverflowError):
            continue
    return stories, {**status, "count": len(stories)}
