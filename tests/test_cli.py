"""The command line, end to end with a simulated network."""
import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from frontier.__main__ import main
from tests.test_xcited import embed, link


class CommandLineTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
        self.post = link("vasuman", int(hour_ago.timestamp() * 1000) - 1288834974657 << 22)
        self.rss = (f'<rss><channel><item><title>Feed story</title><link>https://news.example/1</link>'
                    f'<pubDate>{format_datetime(hour_ago)}</pubDate><description><![CDATA[See '
                    f'<a href="{self.post}">this</a>]]></description></item></channel></rss>').encode()
        (self.folder / "sources.json").write_text(json.dumps(
            [{"name": "Daily", "category": "News", "url": "https://news.example/feed"}]))

    def run_main(self, *options):
        output = self.folder / "out" / "frontier.html"
        argv = ["frontier", "--sources", str(self.folder / "sources.json"), "--output", str(output), *options]
        printed = io.StringIO()
        with patch("sys.argv", argv), redirect_stdout(printed), \
                patch("urllib.request.OpenerDirector.open", side_effect=lambda *_, **__: io.BytesIO(self.rss)):
            main()
        issue = json.loads(output.with_suffix(".archive.json").read_text())[0]
        return issue, printed.getvalue()

    def test_cited_posts_join_the_brief_only_when_asked_for(self):
        with patch("http.client.HTTPSConnection") as https:
            response = https.return_value.getresponse.return_value
            response.status, response.read.return_value = embed("vasuman", "An agent post")
            issue, _ = self.run_main()
            self.assertEqual([s["title"] for s in issue["stories"]], ["Feed story"])
            https.assert_not_called()

            issue, printed = self.run_main("--x-cited")
            self.assertEqual({s["title"]: s["url"] for s in issue["stories"]},
                             {"Feed story": "https://news.example/1", "An agent post": self.post})
            self.assertIn("X 1 entries", printed)
            self.assertIn("They may have posted", printed)

    def test_an_x_outage_still_publishes_the_brief(self):
        with patch("http.client.HTTPSConnection") as https:
            https.return_value.request.side_effect = OSError("token-123")
            issue, printed = self.run_main("--x-cited")
        self.assertEqual([s["title"] for s in issue["stories"]], ["Feed story"])
        self.assertTrue(issue["sources"][-1]["error"])
        self.assertNotIn("token-123", printed)

    def test_a_missing_or_damaged_export_still_publishes_the_brief(self):
        damaged = self.folder / "damaged.json"
        damaged.write_text("{")
        for path in (damaged, self.folder / "missing.json"):
            with self.subTest(path=path.name):
                issue, _ = self.run_main("--x-import", str(path))
                self.assertEqual([s["title"] for s in issue["stories"]], ["Feed story"])
                self.assertTrue(issue["sources"][-1]["error"])
