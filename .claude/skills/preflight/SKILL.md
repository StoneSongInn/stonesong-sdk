---
name: preflight
description: Pre-commit and pre-PR checklist for stonesong-sdk. Use before committing, pushing, or opening a pull request.
---

# Preflight

The repository is public, so every commit on `main` should be clean.

1. `make all` passes (policy checks, linters, tests in all three languages).
   Report failures with their output; do not commit around them.
2. `git status` and `git diff`: only intended files, nothing generated
   (`__pycache__/`, build output) and no secrets or local settings.
3. Cross-language parity: if a contract changed, `spec/` and the Python, Go,
   and JavaScript implementations all changed together, and conformance
   vectors cover it.
4. Documentation updated where it applies:
   - `USAGE.md` of each touched module (public API changes)
   - `wiki/` pages for user-visible behavior, `wiki/Roadmap.md` for milestone status
   - `CHANGELOG.md` under "Unreleased" for user-facing changes
   - an ADR for project-wide decisions (see the `new-adr` skill)
5. Version unchanged unless releasing (see `docs/adr/0003-versioning.md`).
6. Branch is not `main`. Commit message and pull request title follow
   Conventional Commits (see `CONTRIBUTING.md`). Use one squash-ready pull
   request per change.
