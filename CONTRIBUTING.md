# Contributing

Thanks for your interest in stonesong-sdk. This document describes how changes
are made so the history and the cross-language contracts stay clean.

## Ground rules

1. **No third-party dependencies.** Not at runtime, not in tests, not in
   tooling. Pull requests that add one will be declined. See
   [ADR-0002](docs/adr/0002-zero-dependency-policy.md).
2. **Spec first.** A behavior shared across languages is specified in `spec/`
   (with conformance vectors) before or alongside its implementation. A
   change to a contract must update all three implementations in the same
   pull request. [ADR-0012](docs/adr/0012-contracts-for-sheet-tools.md) lists
   the exception: contracts for tools in other repositories.
3. **Rules as data.** Prefer expressing game rules in `rulesets/` JSON over
   code. Code is for behavior that data cannot express.
4. **Openly licensed game content only.** Game content must come from a source
   whose license permits redistribution (for fifth edition, the System
   Reference Document 5.2.1 under CC-BY-4.0). Follow each publisher's
   attribution instructions exactly; publisher trademarks may appear only in
   `LEGAL.md` and `ATTRIBUTION.md` files. Name the source of every item in the pull request.
   Do not contribute content from any other published book, even paraphrased.
   See [LEGAL.md](LEGAL.md).

## Workflow

- Branch from `main` using a descriptive name: `feat/dice-keep-drop`,
  `fix/go-rng-range`, `docs/architecture`.
- Keep pull requests focused on one change. Pull requests are squash-merged,
  so the pull request title becomes the commit on `main`.
- Run `make all` locally before pushing. CI runs the same targets.

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <summary in the imperative, lowercase, no period>
```

- **Types:** `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`
- **Scopes:** `spec`, `rng`, `dice`, `engine`, `units`, `rulesets`, `srd52`,
  `python`, `go`, `js`, `web`, `repo`

Examples: `feat(dice): add keep-highest modifier`, `docs(spec): define roll result schema`.

## Code style

| Language | Style                                                                 |
|----------|-----------------------------------------------------------------------|
| Python   | PEP 8, type hints on all public APIs, docstrings on public symbols    |
| Go       | `gofmt`, `go vet`, doc comments on exported identifiers               |
| JS       | ES modules, `// @ts-check` with JSDoc types, no build step            |
| All      | `.editorconfig` settings; names match across languages where possible |

Core JavaScript modules (everything under `js/src/` except `js/src/html/`) must
use only language built-ins (no `document`, `window`, or `node:` imports) so they
run unchanged in browsers and Node.

## Documentation

| Audience | Location | Style |
|----------|----------|-------|
| People   | `wiki/`, published to the [GitHub wiki](https://github.com/StoneSongInn/stonesong-sdk/wiki) | Plain language; explain terms |
| Developers and agents | `spec/`, `docs/`, `*/USAGE.md`, `CLAUDE.md`, code comments | Precise and terse |

The wiki is generated from `wiki/`, so edit it through pull requests, not on
GitHub. Update the documentation for both audiences when behavior changes.

## Versioning and releases

All implementations share one version, stored in the root `VERSION` file and
mirrored in each language (`make check` verifies they match). Releases follow
[Semantic Versioning](https://semver.org/) and are recorded in
[CHANGELOG.md](CHANGELOG.md). See [ADR-0003](docs/adr/0003-versioning.md).
`tools/release.py X.Y.Z` prepares a release pull request; tags are pushed
after it is merged.
