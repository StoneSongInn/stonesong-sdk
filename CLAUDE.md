# CLAUDE.md

stonesong-sdk: tabletop RPG tooling with matching Python, Go, and JavaScript
implementations. Public repository: keep history and docs clean.

## Commands

`make all` (policy checks, lint, tests) must pass before any commit. Narrower targets:
`make check`, `make lint`, `make test-py|test-go|test-js`, `make fmt`, `make vectors`, `make bundle`, `make wiki-diff`.

## Rules

- **Zero dependencies**, runtime and tooling, in every language. Never add a
  package, lockfile, CDN link, or unpinned action. See `docs/adr/0002-zero-dependency-policy.md`.
- **Spec first**: shared behavior is defined in `spec/` (grammar, schemas,
  conformance vectors) and implemented in all three languages in the same change.
  Exception until M9: `spec/characters.md` (ADR-0012).
- **Game rules live here**, not in Tome, scribe or other StoneSongInn projects (ADR-0012).
- **Rules as data** in `rulesets/`; lower layers never depend on a specific ruleset.
- **Legal compliance** (`LEGAL.md`): openly licensed game content only (fifth
  edition: SRD 5.2.1, CC-BY-4.0); every `rulesets/<id>/` needs `ATTRIBUTION.md`.
  Publisher names and trademarks appear only in `LEGAL.md` and `ATTRIBUTION.md`;
  elsewhere say "fifth edition" or "5E compatible".
- Conventional Commits, feature branches, squash-merged pull requests. See `CONTRIBUTING.md`.

## Where things are documented

| Audience / topic          | Location                                   |
|---------------------------|--------------------------------------------|
| Architecture and layers   | `docs/architecture.md`                     |
| Decisions                 | `docs/adr/`                                |
| Contracts                 | `spec/`                                    |
| Per-language API and conventions | `python/USAGE.md`, `go/USAGE.md`, `js/USAGE.md` |
| Milestones and status     | `wiki/Roadmap.md`                          |
| Human documentation       | `wiki/` (published to the GitHub wiki; plain language) |

Docs in the repository are agent-facing: precise and terse. The wiki is for
people. Update both when behavior changes.

## Skills and tools

Project skills live in `.claude/skills/` (`implement-contract`, `preflight`,
`new-adr`, `sync-wiki`, `release`). Supporting scripts live in `tools/` (stdlib Python).
When a repeated workflow emerges, add a skill or script for it rather than
repeating the steps by hand.
