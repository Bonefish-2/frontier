"""Watchlist posts cited by feeds, read through X's public embed API. Offline: every response is simulated."""
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from frontier.xfeed import collect_cited

NOW = datetime(2026, 12, 29, 8, 0, tzinfo=timezone.utc)


def post_id(day, hour, serial=0):
    """An ID like X's own: the creation time in milliseconds, then 22 bits of serial number."""
    made = datetime(2026, 12, day, hour, tzinfo=timezone.utc)
    return str((int(made.timestamp() * 1000) - 1288834974657 << 22) + serial)


def link(handle, post):
    return f"https://x.com/{handle}/status/{post}"


def page(*links):
    return "".join(f'<item><![CDATA[<a href="{u}">post</a>]]></item>' for u in links).encode()


def embed(handle, text, attributes=""):
    return 200, json.dumps({
        "author_name": "Someone", "author_url": f"https://x.com/{handle}",
        "html": f'<blockquote class="twitter-tweet"{attributes}><p lang="en" dir="ltr">{text}</p>'
                f'&mdash; Someone (@{handle}) <a href="https://x.com/">December 29, 2026</a></blockquote>',
    }).encode()


class CitedPostsTest(unittest.TestCase):
    def setUp(self):
        patcher = patch("http.client.HTTPSConnection")
        self.addCleanup(patcher.stop)
        self.https = patcher.start()
        self.client = self.https.return_value
        self.client.request.side_effect = self.request
        self.client.getresponse.side_effect = self.respond
        self.replies, self.asked = {}, []

    def request(self, method, url, **_):
        self.asked.append(parse_qs(urlsplit(url).query)["url"][0])

    def respond(self):
        reply = self.replies[self.asked[-1].rsplit("/", 1)[-1]]
        if isinstance(reply, Exception):
            raise reply
        response = unittest.mock.Mock(status=reply[0])
        response.read.return_value = reply[1]
        return response

    def collect(self, pages, handles=("OpenAI",), **options):
        return collect_cited(pages, list(handles), NOW, **options)

    def test_a_cited_watchlist_post_becomes_a_story_dated_by_its_id(self):
        new = post_id(29, 4)
        self.replies[new] = embed("OpenAI", 'A smaller model.<br><br>It&#39;s out <a href="https://t.co/aB1">'
                                            'pic.twitter.com/aB1</a>')
        stories, status = self.collect([page(link("openai", new) + "?s=20")])
        self.assertEqual(stories, [{
            "title": "A smaller model. It's out", "summary": "", "url": link("OpenAI", new),
            "source": "@OpenAI", "published": "2026-12-29T04:00:00+00:00", "category": "X",
        }])
        self.assertEqual(status, {"name": "X", "category": "X", "count": 1, "error": None})
        self.assertEqual(self.https.call_args.args, ("publish.x.com",))

    def test_only_recent_posts_by_watched_accounts_are_requested_and_each_only_once(self):
        new, old, future, other = post_id(29, 4), post_id(27, 4), post_id(29, 9), post_id(29, 5)
        self.replies[new] = embed("OpenAI", "News")
        links = [link("OpenAI", new), link("OpenAI", new).replace("x.com", "twitter.com"), link("OpenAI", old),
                 link("OpenAI", future), link("Stranger", other), link("OpenAI", 20)]
        stories, _ = self.collect([page(*links), page(*links)])
        self.assertEqual(self.asked, [link("OpenAI", new)])
        self.assertEqual(len(stories), 1)

    def test_the_window_follows_the_requested_hours(self):
        old = post_id(27, 9)
        self.replies[old] = embed("OpenAI", "News")
        self.assertEqual(self.collect([page(link("OpenAI", old))])[1]["count"], 0)
        self.assertEqual(self.collect([page(link("OpenAI", old))], hours=48)[1]["count"], 1)

    def test_a_link_naming_the_wrong_account_is_rejected(self):
        # X answers with the real author's post whatever handle the link names.
        fake = post_id(29, 4)
        self.replies[fake] = embed("Impostor", "Attributed to someone else")
        self.assertEqual(self.collect([page(link("OpenAI", fake))])[0], [])

    def test_replies_reposts_and_posts_without_words_are_left_out(self):
        reply, repost, bare, gone = (post_id(29, hour) for hour in (1, 2, 3, 4))
        self.replies = {reply: embed("OpenAI", "Yes, exactly", ' data-conversation="none"'),
                        repost: embed("OpenAI", "RT @other: News"),
                        bare: embed("OpenAI", '<a href="https://t.co/x1">https://t.co/x1</a>'),
                        gone: (404, b"<html>Nothing to see here</html>")}
        stories, status = self.collect([page(*(link("OpenAI", i) for i in self.replies))])
        self.assertEqual((stories, status["count"], status["error"]), ([], 0, None))

    def test_finding_nothing_is_reported_as_unknown_coverage_not_as_a_quiet_account(self):
        new = post_id(29, 4)
        self.replies[new] = embed("OpenAI", "News")
        _, status = self.collect([page(link("OpenAI", new))], ["OpenAI", "@vasuman"])
        self.assertIsNone(status["error"])
        self.assertIn("@vasuman", status["note"])
        self.assertNotIn("@OpenAI", status["note"])
        self.assertIn("They may have posted", status["note"])

    def test_no_feeds_or_bad_handles_are_failures(self):
        for pages, handles in [([], ["OpenAI"]), ([page()], []), ([page()], ["bad handle"])]:
            stories, status = self.collect(pages, handles)
            self.assertEqual(stories, [])
            self.assertTrue(status["error"])
        self.https.assert_not_called()

    def test_one_unreadable_post_does_not_hide_the_others(self):
        good, bad = post_id(29, 4), post_id(29, 5)
        self.replies = {good: embed("OpenAI", "News"), bad: (200, b"not json")}
        stories, status = self.collect([page(link("OpenAI", good), link("OpenAI", bad))])
        self.assertEqual(len(stories), 1)
        self.assertIsNone(status["error"])
        self.assertIn("1 cited post could not be read", status["note"])

    def test_an_outage_is_an_error_and_stops_after_three_attempts(self):
        for fault in [TimeoutError("private detail"), (403, b""), (429, b""), (503, b"")]:
            with self.subTest(fault=fault):
                self.asked = []
                posts = [post_id(29, 4, n) for n in range(8)]
                self.replies = dict.fromkeys(posts, fault)
                stories, status = self.collect([page(*(link("OpenAI", i) for i in posts))])
                self.assertEqual((stories, len(self.asked)), ([], 3))
                self.assertTrue(status["error"])
                self.assertNotIn("private", str(status))

    def test_requests_are_capped_and_the_newest_posts_come_first(self):
        posts = [post_id(29, 4, n) for n in range(60)]
        self.replies = {i: embed("OpenAI", f"News {i}") for i in posts}
        stories, status = self.collect([page(*(link("OpenAI", i) for i in posts))])
        self.assertEqual(len(self.asked), 50)
        self.assertEqual(self.asked[0], link("OpenAI", posts[-1]))
        self.assertIn("10 cited posts could not be read", status["note"])

    def test_a_second_run_reads_known_posts_from_the_local_cache(self):
        new = post_id(29, 4)
        self.replies[new] = embed("OpenAI", "News")
        with TemporaryDirectory() as folder:
            cache = Path(folder) / "new" / "x.json"
            first = self.collect([page(link("OpenAI", new))], cache=cache)
            self.assertEqual(self.collect([page(link("OpenAI", new))], cache=cache), first)
            self.assertEqual(len(self.asked), 1)
            cache.write_text("damaged")
            self.assertEqual(self.collect([page(link("OpenAI", new))], cache=cache), first)
            self.assertEqual(len(self.asked), 2)

    def test_cached_posts_are_still_returned_during_an_outage(self):
        known = post_id(29, 4)
        self.replies[known] = embed("OpenAI", "News")
        with TemporaryDirectory() as folder:
            cache = Path(folder) / "x.json"
            self.collect([page(link("OpenAI", known))], cache=cache)
            newer = [post_id(29, 5, n) for n in range(5)]
            self.replies = dict.fromkeys(newer, TimeoutError())
            links = [link("OpenAI", i) for i in [known, *newer]]
            for _ in range(2):  # An outage must not empty the cache either.
                stories, status = self.collect([page(*links)], cache=cache)
                self.assertEqual([story["url"] for story in stories], [link("OpenAI", known)])
                self.assertIn("5 cited posts could not be read", status["note"])
