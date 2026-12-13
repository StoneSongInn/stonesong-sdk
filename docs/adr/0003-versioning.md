# ADR-0003: One shared version for all implementations

- **Status:** Accepted
- **Date:** 2026-12-12

## Context

The Python, Go, and JavaScript implementations satisfy the same contracts in
`spec/`. Independent version numbers would require a compatibility matrix to say
which versions agree with each other.

## Decision

- All implementations share one [Semantic Versioning](https://semver.org/)
  version, stored in the root `VERSION` file and mirrored in each language's
  metadata. `tools/check_policy.py` verifies that they match.
- A release is tagged `vX.Y.Z`. Because the Go module lives in the `go/`
  subdirectory, the same commit is also tagged `go/vX.Y.Z`, as Go modules
  require.
- Changes are recorded in `CHANGELOG.md` using the Keep a Changelog format.
- While the version is below 1.0.0, minor releases may contain breaking changes.

## Consequences

- One number tells users which implementations are compatible.
- A release may bump a language whose code did not change. This is acceptable
  because the contracts are versioned as a whole.
