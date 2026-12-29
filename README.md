# Frontier

Turn the last 24 hours of AI news into one short morning read. Frontier checks public newsroom, newsletter and lab feeds, picks up to ten stories and builds a single HTML file. Open it offline, search by topic, save a story or follow the headline to the original publisher.

**Python 3.9+ · No server · No API key for the default edition**

## Read your first issue

```sh
git clone https://github.com/Bonefish-2/frontier.git
cd frontier
python3 -m frontier --open
```

On macOS you can also run [Refresh.command](Refresh.command) from the project folder. On Windows, use `py -m frontier --open` in the cloned directory. The first run needs internet access to fetch feeds.

- **Briefing** shows the main headlines, publisher excerpts and quick reads. Use the category buttons or search box to narrow the list.
- **Sources** shows each feed’s health and the number of items it returned before date filtering. A healthy feed may have no story today.
- **Saved** stores bookmarks in this browser. Keep opening the same file path. Private browsing and some browsers limit local file storage.
- **Archive** includes up to 14 editions. Running again on the same local date replaces that day’s issue.

Run the command whenever you want a fresh edition. There is no background job. Generation writes `build/frontier.html` and `build/frontier.archive.json`. Keep both local. The HTML embeds the archive, including any imported posts, and the archive file supplies history for future runs.

## Tune the selection

Edit [sources.json](sources.json) to add trusted public HTTPS RSS or Atom feeds. Each entry has a unique `name`, a `category` and a feed `url`. Use AI-specific sources where possible. Frontier trusts the publisher’s subject selection. Avoid private URLs, access tokens and untrusted catalogs.

```sh
python3 -m frontier --hours 48 --open
python3 -m frontier --sources sources.json --output build/weekend.html --hours 72
```

Frontier drops future and out-of-window entries. It groups matching URLs or normalized headlines, boosts stories reported by multiple publishers and weights a small list of AI topics. Each publisher gets a turn before a second story can appear. A source contributes at most two stories. The reader uses short publisher excerpts, with no external model or fact-checking step. Different headlines about the same event can still appear separately.

## Optional X coverage

[accounts.json](accounts.json) lists public X handles and display names. The default edition shows the watchlist without connecting to X.

**Cited posts** are free and need no account. Newsletters often link to X posts, so Frontier can pick out links to watchlist accounts from the feeds it already downloads.

```sh
python3 -m frontier --x-cited --open
```

Each post is read once through X’s public [embed API](https://docs.x.com/x-for-websites/oembed-api), which confirms the author and text. Replies and reposts are skipped, and at most 50 new posts are read per run. Results are cached next to the edition. The embed API cannot list an account’s posts, so this only finds posts that a feed links to. The Sources view names accounts with no result, because they may still have posted. It works best with accounts that your newsletters often quote.

**Local import** accepts an [Agent Reach](https://github.com/Panniantong/Agent-Reach) result containing `ok: true` and an `items` array. Each post needs a matching watchlist status URL and text. The date comes from the post ID, or from an ISO timestamp with an offset for posts made before November 2010. Unrelated accounts and posts outside the `--hours` window are skipped. Use data you have permission to process.

```sh
python3 -m frontier --x-import /path/to/posts.json --open
```

**Optional paid search** requires an X developer account and `X_BEARER_TOKEN` set outside the repository. Only the explicit `--x` flag triggers a request. One [recent search](https://docs.x.com/x-api/posts/search-recent-posts) covers up to 20 handles and returns at most 25 posts in total, excluding replies and reposts. The search follows `--hours`, up to seven days, and the 25-post limit stays the same. Check [X pricing](https://docs.x.com/x-api/getting-started/pricing) before enabling it.

Frontier never reads browser cookies or automates a signed-in session. Agent Reach is optional and installed separately. Its public search can be incomplete or rate-limited.

## Contribute

Run `python3 -m unittest discover -v` from the repository root. Tests use local examples and simulated network responses. The five optional reader checks need Playwright for Python and Google Chrome. Install Playwright in a virtual environment with `python3 -m pip install playwright`, then repeat the command.

Useful contributions include regional feeds, better detection of duplicate stories, accessibility fixes and tests for new feed formats. Include a small synthetic example and the behavior you expect. Leave credentials, real inbox exports, generated editions and private source lists out of pull requests.

[MIT license](LICENSE) covers the project code. Publisher content remains with its respective owners.
