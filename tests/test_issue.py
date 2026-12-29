from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from frontier.issue import publish

NOW = datetime(2026, 12, 29, 7, tzinfo=timezone.utc)
ARTICLE = dict(title='New horizons </script><script>window.pwned=1</script>', summary='A new model',
               url='https://example.org/new', source='Daily', published=NOW.isoformat(), category='News')
STATUS = dict(name='Daily', category='News', count=1, error=None)


class IssueTest(TestCase):
    def test_issue_embeds_the_headline_as_inert_data(self):
        with TemporaryDirectory() as d:
            path = Path(d) / 'index.html'
            publish(path, [ARTICLE], [STATUS], NOW, 24)
            content = path.read_text()
            self.assertIn('New horizons', content)
            self.assertNotIn('<script>window.pwned', content)

    def test_total_outage_keeps_the_last_readable_issue(self):
        with TemporaryDirectory() as d:
            path = Path(d) / 'index.html'
            path.write_text('yesterday')
            with self.assertRaises(RuntimeError):
                publish(path, [], [dict(STATUS, error='Timed out', count=0)], NOW, 24)
            self.assertEqual(path.read_text(), 'yesterday')

    def test_reruns_replace_today_and_keep_previous_dates_in_archive(self):
        with TemporaryDirectory() as d:
            path = Path(d) / 'frontier.html'
            for day, title in [(28, 'Earlier issue'), (29, 'Superseded issue'), (29, 'Final issue')]:
                now = NOW.replace(day=day)
                publish(path, [dict(ARTICLE, title=title, published=now.isoformat())], [STATUS], now, 24)
            reader = path.read_text()
            self.assertIn('Earlier issue', reader)
            self.assertIn('Final issue', reader)
            self.assertNotIn('Superseded issue', reader)
