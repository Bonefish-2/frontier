from datetime import datetime, timezone, timedelta
from unittest import TestCase

from frontier.brief import brief

NOW = datetime(2026, 12, 29, 7, tzinfo=timezone.utc)

def article(title, hours=2, source='The Daily', category='News', url=None):
    return dict(title=title, summary='New research on multilingual voice models.',
                source=source, category=category, url=url or 'https://example.org/' + title.split()[0],
                published=(NOW - timedelta(hours=hours)).isoformat())

class BriefTest(TestCase):
    def test_only_stories_published_during_the_lookback_appear(self):
        editions = [article('Older analysis', 25), article('Future news', -2), article('Today')]
        self.assertEqual([s['title'] for s in brief(editions, NOW)], ['Today'])

    def test_syndication_collapses_without_losing_source_links(self):
        same = 'A startup releases a multilingual voice model for small devices'
        items = [article(same, url='https://a.org/1?utm_source=abc'),
                 article('An updated headline', url='https://a.org/1#section'),
                 article(same.upper() + '!', source='Wire', url='https://b.org/2')]
        stories = brief(items, NOW)
        self.assertEqual(len(stories), 1)
        self.assertEqual(stories[0]['also'], [{'source': 'Wire', 'url': 'https://b.org/2'}])

    def test_multiple_outlets_take_priority_and_one_feed_cannot_fill_the_brief(self):
        items = [article(f'{i} minor roundup', hours=1) for i in range(8)]
        items.extend([article('Orbital multilingual model release', source='A', hours=7),
                      article('Orbital multilingual model release', source='B', hours=7),
                      article('Modern benchmarks', hours=9, source='Labs', category='Research')])
        self.assertEqual([s['source'] for s in brief(items, NOW)], ['A', 'The Daily', 'Labs', 'The Daily'])

    def test_long_descriptions_become_short_complete_excerpts(self):
        item = article('A larger multilingual model')
        item['summary'] = 'This model works offline on a phone. ' + 'Some more information ' * 60
        self.assertEqual(brief([item], NOW)[0]['summary'], 'This model works offline on a phone.')

    def test_feature_research_ahead_of_generic_headlines_and_omit_image_captions(self):
        story = article('Researchers measure the strength of AI agents', hours=4, source='Wire')
        tip = dict(article('Seven search tips', hours=1), summary='Animation with color backgrounds and icons.')
        result = brief([tip, story], NOW)
        self.assertEqual([(s['title'], s['summary']) for s in result],
                         [(story['title'], story['summary']), (tip['title'], '')])

    def test_limit_protects_reading_time_and_reserves_room_for_other_sections(self):
        items = [article(f'{i} AI story', source=f'Wire {i}') for i in range(15)]
        items.append(article('The weekend newsletter', hours=9, category='Newsletters', source='Weekly'))
        selection = brief(items, NOW)
        self.assertEqual(len(selection), 10)
        self.assertIn('Weekly', [s['source'] for s in selection])

    def test_analysis_about_ai_coding_outranks_a_single_product_rollout(self):
        items = [article('Company rolls out insurance AI agents', hours=1),
                 article('AI coding agents cut computing costs', hours=2, source='Wire')]
        self.assertEqual(brief(items, NOW)[0]['source'], 'Wire')
