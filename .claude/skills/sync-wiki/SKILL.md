---
name: sync-wiki
description: Preview or publish the repository's wiki/ folder to the GitHub wiki. Use after wiki/ pages change and are merged, or when asked to update or publish the wiki.
---

# Sync the wiki

`wiki/` in this repository is the source of truth for the GitHub wiki.
`tools/sync_wiki.py` copies it into the wiki's git repository.

1. Run `make wiki-diff` (dry run). Read the diff.
   - Removals or changes you did not make mean someone edited the wiki on
     GitHub. Port those edits into `wiki/` (in a pull request) before
     publishing, or they are lost.
2. Publishing is public and outward-facing: **ask the user before pushing**,
   showing the `--stat` summary.
3. Run `make wiki-publish`. It refuses if `wiki/` has uncommitted changes.
   Prefer publishing from `main` after the pull request merges, so the wiki
   matches released documentation.

## Writing wiki pages

- Audience: people, including readers new to programming concepts. Explain
  terms; prefer plain language over precision. Precise, agent-facing detail
  belongs in `spec/`, `USAGE.md`, and `docs/`.
- File `Page-Name.md` becomes page "Page Name". Link between pages with
  `[[Page Name]]`. Link to repository files with absolute
  `https://github.com/StoneSongInn/stonesong-sdk/blob/main/...` URLs.
- Add new pages to `_Sidebar.md`. Update `Roadmap.md` when a milestone changes
  status.
