"""Publish a self-contained offline reader, without a hosting dependency."""
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .brief import brief

WEB = Path(__file__).resolve().parents[1] / 'web'


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode='w', dir=path.parent, encoding='utf-8', delete=False) as f:
        f.write(text)
    Path(f.name).replace(path)


def publish(path, articles, statuses, now, hours):
    if not articles:
        raise RuntimeError("No readable articles returned. Previous edition preserved.")
    accounts = json.loads((WEB.parent / 'accounts.json').read_text(encoding='utf-8'))
    issue = dict(accounts=accounts, created=now.isoformat(), hours=hours, sources=statuses,
                 stories=brief(articles, now, hours))
    archive = path.with_suffix('.archive.json')
    history = json.loads(archive.read_text(encoding='utf-8')) if archive.exists() else []
    issues = [issue] + [e for e in history if e['created'][:10] != now.date().isoformat()][:13]

    data = json.dumps(issues, ensure_ascii=False).replace('<', r'\u003c')
    html = (WEB / 'index.html').read_text(encoding='utf-8')
    html = html.replace('/*THEME*/', (WEB / 'style.css').read_text(encoding='utf-8'))
    html = html.replace('/*APP*/', (WEB / 'landscape.js').read_text(encoding='utf-8') + '\n' + (WEB / 'app.js').read_text(encoding='utf-8'))
    _write(path, html.replace('/*DATA*/', data))
    _write(archive, json.dumps(issues))
