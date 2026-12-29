"""X v2 Recent Search response examples, kept offline to avoid charges."""

import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from frontier.xfeed import collect_x, import_x


class XFeedTest(unittest.TestCase):
    now = datetime(2026, 12, 29, 8, 0, tzinfo=timezone.utc)

    def setUp(self):
        patcher = patch("http.client.HTTPSConnection")
        self.addCleanup(patcher.stop)
        self.https = patcher.start()
        self.connection = self.https.return_value
        self.response = self.connection.getresponse.return_value
        self.response.status = 200

    def test_one_search_returns_original_posts_as_linked_stories(self):
        self.response.read.return_value = json.dumps({
            "data": [{"author_id": "11", "id": "456", "text": "Introducing a smaller model.",
                      "created_at": "2026-12-29T04:30:22.000Z"}],
            "includes": {"users": [{"id": "11", "username": "OpenAI"}]},
            "meta": {"result_count": 1, "next_token": "unused"},
        }).encode()
        articles, status = collect_x(["@openai", "DeepMind"], "dummy", self.now)
        self.assertEqual(status, {"name": "X", "category": "X", "count": 1, "error": None})
        self.assertEqual(articles, [{
            "title": "Introducing a smaller model.", "summary": "",
            "url": "https://x.com/OpenAI/status/456", "source": "@OpenAI",
            "published": "2026-12-29T04:30:22+00:00", "category": "X",
        }])
        self.connection.request.assert_called_once()
        method, url = self.connection.request.call_args.args
        self.assertEqual((method, urlsplit(url).path), ("GET", "/2/tweets/search/recent"))
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["query"], ["(from:openai OR from:DeepMind) -is:retweet -is:reply"])
        self.assertEqual(query["start_time"], ["2026-12-28T08:00:00Z"])
        self.assertEqual(query["max_results"], ["25"])
        self.assertEqual(self.connection.request.call_args.kwargs["headers"]["Authorization"],
                         "Bearer dummy")

    def test_bad_configuration_never_makes_a_billable_request(self):
        for handles, token in [([], "dummy"), (["OpenAI"], "  "), (["bad OR from:foo"], "a"),
                               (["X" * 16], "a"), (["abc"], "a\r\n"), ([None], "a"),
                               ([f"user_{i}" for i in range(21)], "a")]:
            with self.subTest(handles=handles):
                articles, status = collect_x(handles, token, self.now)
                self.assertEqual(articles, [])
                self.assertTrue(status["error"])
                self.https.assert_not_called()

    def test_quiet_day_is_a_successful_search(self):
        self.response.read.return_value = b'{"meta":{"result_count":0}}'
        articles, status = collect_x(["OpenAI"], "dummy", self.now)
        self.assertEqual((articles, status["count"], status["error"]), ([], 0, None))

    def test_the_search_window_follows_the_requested_hours_up_to_the_api_limit(self):
        self.response.read.return_value = b'{"meta":{"result_count":0}}'
        for hours, start in [(48, "2026-12-27T08:00:00Z"), (168, "2026-12-22T09:00:00Z")]:
            collect_x(["OpenAI"], "dummy", self.now, hours)
            query = parse_qs(urlsplit(self.connection.request.call_args.args[1]).query)
            self.assertEqual(query["start_time"], [start])
            self.assertEqual(query["max_results"], ["25"])

    def test_a_full_page_says_that_older_posts_were_not_read(self):
        self.response.read.return_value = json.dumps({
            "data": [{"author_id": "1", "id": str(i), "text": f"News {i}",
                      "created_at": "2026-12-29T04:30:22.000Z"} for i in range(25)],
            "includes": {"users": [{"id": "1", "username": "OpenAI"}]},
            "meta": {"result_count": 25, "next_token": "more"},
        }).encode()
        _, status = collect_x(["OpenAI"], "dummy", self.now)
        self.assertEqual((status["count"], status["error"]), (25, None))
        self.assertIn("newest 25", status["note"])

    def test_api_failure_does_not_expose_secrets_or_retry(self):
        self.response.status = 401
        self.response.read.return_value = b'{"detail":"invalid Bearer fake-token"}'
        articles, status = collect_x(["OpenAI"], "fake-token", self.now)
        self.assertEqual(articles, [])
        self.assertIn("401", status["error"])
        self.assertNotIn("fake-token", str(status))
        self.connection.request.assert_called_once()

    def test_interrupted_or_malformed_search_leaves_other_feeds_usable(self):
        for fault in [TimeoutError("fake-token"), b'{"errors":[{"detail":"fake-token"}]}',
                      b'{"data":[{}]}', b'invalid json']:
            self.response.read.side_effect = [fault]
            stories, status = collect_x(["OpenAI"], "fake-token", self.now)
            self.assertEqual(stories, [])
            self.assertTrue(status["error"])
            self.assertNotIn("fake-token", str(status))

    def test_only_requested_authors_and_current_posts_make_the_brief(self):
        def post(post_id, author="1", day=29):
            return {"author_id": author, "id": post_id, "text": "Brief news",
                    "created_at": f"2026-12-{day}T01:00:00Z"}

        self.response.read.return_value = json.dumps({
            "data": [post("1", "2"), post("2", day=28), post("3", day=30),
                     post("4"), post("5", "3"), post("bad-url#fragment")],
            "includes": {"users": [{"id": "1", "username": "OpenAI"},
                                   {"id": "2", "username": "OtherUser"}]},
            "meta": {"result_count": 6},
        }).encode()
        stories, status = collect_x(["openai"], "dummy", self.now)
        self.assertEqual([story["url"] for story in stories], ["https://x.com/OpenAI/status/4"])
        self.assertEqual(status["count"], 1)

    def test_long_posts_use_a_compact_title_and_excerpt(self):
        self.response.read.return_value = json.dumps({
            "data": [{"author_id": "11", "id": "456", "text":
                      "A new model is available.\n\n" + "Details. " * 20,
                      "created_at": "2026-12-29T04:30:22.000Z"}],
            "includes": {"users": [{"id": "11", "username": "OpenAI"}]},
            "meta": {"result_count": 1},
        }).encode()
        stories, _ = collect_x(["openai"], "dummy", self.now)
        self.assertEqual(stories[0]["title"], "A new model is available.")
        self.assertEqual(stories[0]["summary"], ("Details. " * 20).strip())


class LocalXImportTest(unittest.TestCase):
    item = {"url": "https://twitter.com/OpenAI/status/123?s=20",
            "text": "A test post.", "published_at": "2026-12-29T04:30:22+01:00"}

    def test_import_canonicalizes_public_post_links_and_timestamps(self):
        articles, status = import_x({"ok": True, "items": [self.item]}, ["@openai"])
        self.assertEqual(status, {"name": "X", "category": "X", "count": 1, "error": None})
        self.assertEqual(articles, [{
            "title": "A test post.", "summary": "",
            "url": "https://x.com/OpenAI/status/123", "source": "@OpenAI",
            "published": "2026-12-29T03:30:22+00:00", "category": "X",
        }])

    def test_only_accepts_allowed_handles_and_dated_x_status_links(self):
        items = [None, {"url": "bad"}, {**self.item, "published_at": "2026-12-29"},
                 {**self.item, "published_at": "not a date"}, {**self.item, "text": []},
                 {**self.item, "url": "https://x.com/Imposter/status/42"},
                 {**self.item, "url": "https://x.com.example.org/OpenAI/status/33"},
                 {**self.item, "url": "https://x.com/OpenAI/status/9/embedded"},
                 {**self.item, "url": "https://x.com/OpenAI/status/1"}]
        stories, status = import_x({"ok": True, "items": items}, ["openai"])
        self.assertEqual([s["url"] for s in stories], ["https://x.com/OpenAI/status/1"])
        self.assertEqual(status["count"], 1)

    def test_bad_exports_and_handle_lists_report_safe_failures(self):
        valid = {"ok": True, "items": [self.item]}
        for data, handles in [(None, ["openai"]), ({"ok": True, "items": {}}, ["openai"]),
                              ({**valid, "ok": False, "error": "private"}, ["openai"]),
                              (valid, ["openai", "some/invalid"]), (valid, [None]), (valid, [])]:
            stories, status = import_x(data, handles)
            self.assertEqual(stories, [])
            self.assertTrue(status["error"])
            self.assertNotIn("private", str(status))

    def test_the_post_id_decides_the_date_when_it_records_one(self):
        # This ID and time come from an example in X's API documentation.
        post = {"url": "https://x.com/OpenAI/status/1585047616894574596", "text": "News"}
        for claimed in [{}, {"published_at": None}, {"published_at": "2026-12-29T07:59:00+00:00"}]:
            with self.subTest(claimed=claimed):
                stories, _ = import_x({"ok": True, "items": [{**post, **claimed}]}, ["OpenAI"])
                self.assertEqual([s["published"] for s in stories], ["2022-10-25T23:16:15+00:00"])

    def test_a_very_short_opening_is_not_used_alone_as_the_headline(self):
        text = "Story time! We moved our agents to a smaller model. " + "Details. " * 12
        stories, _ = import_x({"ok": True, "items": [{**self.item, "text": text}]}, ["openai"])
        self.assertEqual(stories[0]["title"], "Story time! We moved our agents to a smaller model.")

    def test_repeated_posts_count_once(self):
        again = {**self.item, "url": "https://x.com/openai/status/123"}
        stories, status = import_x({"ok": True, "items": [self.item, again]}, ["openai"])
        self.assertEqual((len(stories), status["count"]), (1, 1))

    def test_old_posts_and_silent_accounts_are_not_reported_as_coverage(self):
        now = datetime(2026, 12, 31, 8, 0, tzinfo=timezone.utc)
        for hours, count in [(24, 0), (72, 1)]:
            stories, status = import_x({"ok": True, "items": [self.item]}, ["openai", "vasuman"], now, hours)
            self.assertEqual((len(stories), status["count"], status["error"]), (count, count, None))
            self.assertIn("@vasuman", status["note"])
            self.assertEqual("@openai" in status["note"], count == 0)
