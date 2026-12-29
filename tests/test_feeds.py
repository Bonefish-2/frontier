"""Public import behavior for editor-configured RSS and Atom feeds."""

import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import URLError

from frontier.feeds import collect, parse_feed

SOURCE = {"name": "The Journal", "category": "News", "url": "https://journal.example/rss"}
RSS = b"""<rss version="2.0"><channel><item>
<title>Vision &amp; language</title><link>https://journal.example/release</link>
<pubDate>Tue, 29 Dec 2026 01:30:00 -0500</pubDate>
<description><![CDATA[<p>A <b>new</b> model.</p><p>Dogs &amp; cats.</p>]]></description>
</item></channel></rss>"""


class ImportTest(unittest.TestCase):
    def test_rss_article_has_utc_time_and_plain_excerpt(self):
        self.assertEqual(parse_feed(RSS, SOURCE), [{
            "title": "Vision & language",
            "url": "https://journal.example/release",
            "source": "The Journal",
            "category": "News",
            "summary": "A new model. Dogs & cats.",
            "published": "2026-12-29T06:30:00+00:00",
        }])

    def test_atom_prefers_publication_date_and_alternate_link(self):
        atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
          <title>New model</title>
          <link rel="self" href="https://journal.example/entry.xml" />
          <link href="/story" />
          <updated>2026-12-30T00:00:00Z</updated>
          <published>2026-12-29T08:30:00+02:00</published>
          <content type="html">&lt;b&gt;Available&lt;/b&gt; today.</content>
        </entry></feed>"""
        self.assertEqual(parse_feed(atom, SOURCE), [{
            "title": "New model", "url": "https://journal.example/story",
            "source": "The Journal", "category": "News",
            "summary": "Available today.", "published": "2026-12-29T06:30:00+00:00",
        }])

    def test_bad_entries_do_not_spoil_import(self):
        for invalid in (
            b"<link>javascript:alert(1)</link>",
            b"<link>https://[bad</link>",
            b"<link>https://bad host/</link>",
            b"<link>https://user@journal.example</link>",
            b"<link>https://</link>",
            b"<link>https:///story</link>",
            b"<link>#</link>",
            b"<link>https://journal.example/" + b"x" * 8192 + b"</link>",
            b"<link></link>",
            b"<pubDate>Feb 30</pubDate>",
            b"<title></title>",
        ):
            with self.subTest(invalid=invalid[:80]):
                mixed = RSS.replace(b"<item>", b"<item>" + invalid + b"""
                    <title>Bad</title><link>https://journal.example/bad</link>
                    <pubDate>Tue, 29 Dec 2026 10:30:00 GMT</pubDate>
                    </item><item>""")
                self.assertEqual([a["title"] for a in parse_feed(mixed, SOURCE)],
                                 ["Vision & language"])

    def test_syndicated_excerpt_omits_scripting_and_preserves_punctuation(self):
        data = b"""<rss xmlns:dc="http://purl.org/dc/elements/1.1/"
                       xmlns:content="http://purl.org/rss/1.0/modules/content/">
          <channel><item>
            <title>New tool</title><link>https://journal.example/tool</link>
            <dc:date>2026-01-01T00:00:00Z</dc:date>
            <content:encoded><![CDATA[<script>Ignore this</script>
            <style>body{display:none}</style><p>Get <strong>started</strong>.</p>
            <p>This week<br>only.</p>]]></content:encoded>
          </item></channel></rss>"""
        self.assertEqual(parse_feed(data, SOURCE)[0]["summary"], "Get started. This week only.")

    def test_long_posts_become_bounded_excerpts(self):
        data = RSS.replace(b"A <b>new</b> model.", b"Research " * 4000)
        data = data.replace(b"Vision &amp; language", b"Research " * 100)
        article = parse_feed(data, SOURCE)[0]
        self.assertLessEqual(len(article["title"]), 300)
        self.assertLessEqual(len(article["summary"]), 900)
        self.assertTrue(article["summary"].endswith("…"))

    def test_bad_embedded_html_does_not_discard_the_article(self):
        data = RSS.replace(b"A <b>new</b> model.", b"<![broken]>")
        self.assertEqual(parse_feed(data, SOURCE)[0]["title"], "Vision & language")

    def test_bad_feed_documents_are_distinct_from_quiet_feeds(self):
        for data in (b"<rss", b"<html>bot check</html>", b"<rss/>",
                     b'<!DOCTYPE feed [<!ENTITY x "test">]><feed>&x;</feed>'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_feed(data, SOURCE)
        self.assertEqual(parse_feed(b"<rss><channel/></rss>", SOURCE), [])


class CollectTest(unittest.TestCase):
    def test_isolates_bad_sources_and_omits_private_error_details(self):
        def read(request, **_):
            if request.host == "offline.example":
                raise URLError("failed to read /rss?token=private")
            if request.host == "invalid.example":
                return BytesIO(b"<html/>")
            return BytesIO(RSS)

        sources = [dict(SOURCE, name=name, url=f"https://{name}.example/rss")
                   for name in ("offline", "journal", "invalid")]
        with patch("urllib.request.OpenerDirector.open", side_effect=read):
            articles, status = collect(sources)
        self.assertEqual([a["title"] for a in articles], ["Vision & language"])
        self.assertEqual(status, [
            {"name": "offline", "category": "News", "count": 0, "error": "Source unavailable"},
            {"name": "journal", "category": "News", "count": 1, "error": None},
            {"name": "invalid", "category": "News", "count": 0, "error": "Invalid feed"},
        ])

    def test_only_accepts_public_https_source_addresses(self):
        for url in ["http://journal.example/rss", "file:///test.xml",
                    "https://127.0.0.1/feed", "https://localhost/feed",
                    "https://[::1]/feed", "https://user:pass@journal.example/rss"]:
            with self.subTest(url=url), patch(
                "urllib.request.OpenerDirector.open", return_value=BytesIO(RSS)
            ):
                articles, status = collect([dict(SOURCE, url=url)])
                self.assertEqual(articles, [])
                self.assertEqual(status[0]["error"], "Invalid source URL")

    def test_refuses_oversized_downloads(self):
        too_large = BytesIO(RSS + b" " * (8 * 1024 * 1024))
        with patch("urllib.request.OpenerDirector.open", return_value=too_large):
            articles, status = collect([SOURCE])
        self.assertEqual(articles, [])
        self.assertEqual(status[0]["error"], "Feed too large")

    def test_slow_trickle_has_overall_time_budget(self):
        with patch("urllib.request.OpenerDirector.open", return_value=BytesIO(RSS)), \
                patch("frontier.feeds.monotonic", side_effect=[0, 60]):
            articles, status = collect([SOURCE])
        self.assertEqual(articles, [])
        self.assertEqual(status[0]["error"], "Timed out")
