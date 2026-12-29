"""Optional end-to-end checks with Playwright and local Chrome."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tests.test_issue import ARTICLE, STATUS, NOW
from frontier.issue import publish

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipUnless(sync_playwright, 'Browser tests require Playwright and Chrome')
class ReaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(channel='chrome', headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'frontier.html'
        publish(path, [ARTICLE], [STATUS], NOW, 24)
        self.page = self.browser.new_page()
        self.page.set_default_timeout(1200)
        self.addCleanup(self.page.close)
        self.page.goto(path.as_uri())

    def test_headline_links_to_publisher_without_executing_markup(self):
        link = self.page.get_by_role('link', name='New horizons', exact=False)
        self.assertEqual(link.get_attribute('href'), ARTICLE['url'])
        self.assertFalse(self.page.evaluate('window.pwned'))

    def test_bookmark_survives_reload_and_can_be_removed(self):
        page = self.page
        page.get_by_role('button', name='Save story').click()
        page.reload()
        page.get_by_role('button', name='Saved', exact=True).click()
        self.assertTrue(page.get_by_role('link', name='New horizons').is_visible())
        page.get_by_role('button', name='Remove bookmark').click()
        self.assertTrue(page.get_by_text('No saved stories yet').is_visible())

    def test_mobile_sources_lists_watchlist_and_feed_health(self):
        page = self.page
        page.set_viewport_size(dict(width=375, height=800))
        page.get_by_role('button', name='Sources', exact=True).click()
        self.assertTrue(page.get_by_text('Daily', exact=True).is_visible())
        self.assertTrue(page.get_by_role('link', name='@vasuman').is_visible())
        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth'))

    def test_sources_explains_incomplete_x_coverage(self):
        note = 'No cited post found for @vasuman. They may have <b>posted</b>.'
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'frontier.html'
            x = dict(name='X', category='X', count=2, error=None, note=note)
            publish(path, [ARTICLE], [STATUS, x], NOW, 24)
            self.page.goto(path.as_uri())
            self.page.get_by_role('button', name='Sources', exact=True).click()
            self.assertTrue(self.page.get_by_text('2 posts imported. ' + note).is_visible())

    def test_find_stories_in_a_previous_edition(self):
        page = self.page
        with TemporaryDirectory() as d:
            path = Path(d) / 'frontier.html'
            first = NOW.replace(day=28)
            publish(path, [dict(ARTICLE, title='Earlier headline', published=first.isoformat())], [STATUS], first, 24)
            publish(path, [ARTICLE], [STATUS], NOW, 24)
            page.goto(path.as_uri())
            page.get_by_role('button', name='Archive').click()
            page.get_by_role('button', name='December 28', exact=False).click()
            self.assertTrue(page.get_by_role('link', name='Earlier headline').is_visible())
            page.get_by_role('searchbox').fill('Impossible')
            self.assertTrue(page.get_by_text('No matching stories').is_visible())
            page.get_by_role('searchbox').fill('earlier')
            self.assertTrue(page.get_by_role('link', name='Earlier headline').is_visible())
