"""Generate Frontier locally. Run python3 -m frontier --help for options."""
import argparse
import json
import os
from datetime import datetime
from pathlib import Path

from .feeds import collect
from .issue import publish
from .xfeed import collect_x, import_x


def main():
    parser = argparse.ArgumentParser(description='Build a local Frontier morning edition.')
    parser.add_argument('--sources', type=Path, default=Path('sources.json'))
    parser.add_argument('--output', type=Path, default=Path('build/frontier.html'))
    parser.add_argument('--hours', type=int, default=24, choices=range(1, 169), metavar='1–168')
    x = parser.add_mutually_exclusive_group()
    x.add_argument('--x-import', type=Path, help='Read a local Agent Reach X export (JSON)')
    x.add_argument('--x', action='store_true',
                   help='Opt into one potentially billable X search (requires X_BEARER_TOKEN)')
    parser.add_argument('--open', action='store_true', help='Open the result in your default browser')
    args = parser.parse_args()
    if args.x and not os.getenv('X_BEARER_TOKEN'):
        parser.error('Set X_BEARER_TOKEN outside the repository to enable X.')
    catalog = json.loads(args.sources.read_text(encoding='utf-8'))
    articles, statuses = collect(catalog)
    now = datetime.now().astimezone()
    if args.x or args.x_import:
        handles = list(json.loads(Path('accounts.json').read_text(encoding='utf-8')))
        if args.x_import:
            posts, status = import_x(json.loads(args.x_import.read_text(encoding='utf-8')), handles)
        else:
            posts, status = collect_x(handles, os.environ['X_BEARER_TOKEN'], now)
        articles.extend(posts)
        statuses.append(status)
    for status in statuses:
        print(status['name'], status['error'] or str(status['count']) + ' entries')
    try:
        publish(args.output, articles, statuses, now, args.hours)
    except RuntimeError as err:
        parser.exit(1, str(err) + '\n')
    print(args.output.resolve())
    if args.open:
        import webbrowser
        webbrowser.open(args.output.resolve().as_uri())


if __name__ == '__main__':
    main()
