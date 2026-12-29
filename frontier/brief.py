"""Select stories for a single edition without network or disk access."""
import re
from datetime import datetime, timedelta
from urllib.parse import parse_qsl, urlsplit


def _url_key(url):
    u = urlsplit(url)
    pairs = sorted((k, v) for k, v in parse_qsl(u.query)
                   if not k.startswith('utm_') and k not in ('fbclid', 'gclid'))
    return (u.hostname, u.port, u.path.rstrip('/'), tuple(pairs))


def brief(articles, now, hours=24):
    start = now - timedelta(hours=hours)
    groups, urls, titles = [], {}, {}
    for item in articles:
        if not start < datetime.fromisoformat(item['published']) <= now:
            continue
        key = _url_key(item['url'])
        title = ' '.join(re.findall(r'\w+', item['title'].casefold()))
        story = urls.get(key) or (titles.get(title) if title else None)
        if not story:
            story = dict(item, summary=_excerpt(item['summary']), also=[])
            groups.append(story)
        elif item['source'] != story['source'] and not any(
                link['source'] == item['source'] for link in story['also']):
            story['also'].append({k: item[k] for k in ('source', 'url')})
        urls[key] = titles[title] = story
    def score(story):
        age = (now - datetime.fromisoformat(story['published'])).total_seconds() / 3600
        priority = re.findall(
            r'\b(researchers?|models?|agents?|export controls?|regulation|benchmarks?|'
            r'chips?|open.weights?|security|safety|AI coding)\b', story['title'], re.I)
        return min(2, len(story['also'])) * 15 + 6 * min(2, len(priority)) - age

    ranked = sorted(groups, key=score, reverse=True)
    picks = []
    for occurrence in (1, 2):
        counts = {}
        for story in ranked:
            name = story['source']
            counts[name] = counts.get(name, 0) + 1
            if counts[name] == occurrence:
                picks.append(story)
    if len(picks) <= 10:
        return picks
    first = {}
    for i, story in enumerate(picks):
        first.setdefault(story['category'], i)
    selected = set(list(first.values())[:10])
    for i in range(len(picks)):
        if len(selected) == 10:
            break
        selected.add(i)
    return [picks[i] for i in sorted(selected)]


def _excerpt(text):
    text = ' '.join(text.split())
    if re.match(r'^(?:animation (?:of|with)|animated .* banner|image of|photo of) ', text, re.I):
        return ''
    if len(text) <= 235:
        return text
    cut = [m.end() for m in re.finditer(r'[.!?](?=\s)', text[:236]) if m.end() >= 30]
    if cut:
        return text[:cut[-1]]
    return text[:232].rsplit(' ', 1)[0].rstrip(',:;') + '…'
