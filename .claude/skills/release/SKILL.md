---
name: release
description: Cut a stonesong-sdk release (shared version, changelog, tags, GitHub release). Use when asked to release, tag, or bump the version.
---

# Release

One version for every language (`docs/adr/0003-versioning.md`). Pushing tags
and publishing a GitHub release are public and hard to undo: get the user's
go-ahead for steps 4 and 5.

1. Pick the version: below 1.0, a minor bump (`0.x.0`) for new features or
   breaking changes, a patch bump for fixes only.
2. On a branch `chore/release-X.Y.Z`: `python3 tools/release.py X.Y.Z`. It sets
   `VERSION` and its mirrors and dates the changelog's Unreleased section.
   Update the Releases table in `wiki/Roadmap.md` and the status lines in
   `README.md` and `wiki/Home.md`. Then run `make all`.
3. Open the pull request `chore(release): X.Y.Z` and merge it after CI passes
   (with the user's go-ahead).
4. Tag the merge commit on `main` with both tags (the Go module is in `go/`):
   `git tag -a vX.Y.Z -m "stonesong-sdk X.Y.Z"`,
   `git tag -a go/vX.Y.Z -m "stonesong-sdk X.Y.Z (Go module)"`, then
   `git push origin vX.Y.Z go/vX.Y.Z`.
5. From the tagged commit, `make dist`, then
   `gh release create vX.Y.Z dist/stonesong-sdk.js dist/SHA256SUMS --title "stonesong-sdk X.Y.Z" --notes-file <file>`,
   with that version's changelog section as the notes. Attach nothing else:
   packages are not published to registries.
6. Publish the wiki (the `sync-wiki` skill).
