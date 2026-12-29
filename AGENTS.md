# Frontier contributor guide

Read [README.md](README.md) for user-visible behavior and [TASKS.md](TASKS.md) for current priorities. Use the same guide for Codex and Claude Code.

- Work on one change at a time. Reproduce the behavior at the public feed, brief or reader interface, then implement the smallest fix and run the relevant checks.
- Keep the default reader local, manual and free of API credentials. Use the Python standard library and local browser assets. Fetch only from the editor-maintained catalog.
- Treat feed text, article links and import data as untrusted. Keep publisher data inert in HTML and allow only web links.
- Run `python3 -m unittest discover -v`. Check the optional browser tests after changing the reader. Keep tests offline, with synthetic fixtures and mocked network responses.
- Keep the working tree free of credentials, generated files and browser session data. Never exercise billable integrations during tests.
- For a two-person or two-agent review, have one author implement on a branch and the reviewer comment on the diff, tests and risks. Avoid concurrent edits to the same files.
