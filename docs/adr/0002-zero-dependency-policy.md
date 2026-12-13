# ADR-0002: Zero-dependency policy

- **Status:** Accepted
- **Date:** 2026-12-12
- **Amended by:** [ADR-0011](0011-shared-workflows.md) (shared workflows)

## Context

Supply-chain attacks (compromised packages, malicious install scripts,
hijacked CDNs and CI actions) are a leading risk for open-source projects, and
the JavaScript ecosystem is especially exposed because one package can pull in
hundreds of transitive dependencies. Each language used here has a standard
library large enough for this project's needs.

## Decision

The project uses no third-party code in any language, including development
tooling:

| Area        | Rule                                                                         |
|-------------|------------------------------------------------------------------------------|
| Python      | Standard library only. Tests use `unittest`; checks use `compileall`. No `[build-system]` until packaging is needed. |
| Go          | `go.mod` has no `require`, `replace`, `toolchain`, or `tool` directives. Checks use `go vet` and `gofmt`. `GOTOOLCHAIN=local`. |
| JavaScript  | `package.json` declares no dependencies and no install scripts, and is `private`. Tests use `node:test`. Types use JSDoc with `// @ts-check`. No bundler. |
| Web         | Pages load nothing from remote origins (no CDNs) and declare a Content-Security-Policy. |
| CI          | Only official `actions/*` actions and StoneSongInn's shared workflows (ADR-0011), pinned to full commit SHAs, with read-only `permissions` and no `pull_request_target`. |
| Lockfiles   | None are permitted, since there is nothing to lock.                          |

`tools/check_policy.py` enforces these rules and runs in CI.

## Consequences

- No third-party code enters the build or runtime, apart from the pinned
  official GitHub Actions and the language toolchains themselves.
- Some conveniences (third-party linters, formatters, test frameworks, and
  bundlers) are unavailable, and some utilities must be written by hand.
- Publishing to PyPI or npm later will need a reviewed exception for build
  tooling, recorded in a new ADR.
