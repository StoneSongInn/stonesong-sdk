# ADR-0011: Use the organization's shared workflows

- **Status:** Accepted
- **Date:** 2026-12-13 (`triage.yml` and `milestone.yml` added the same day; `automerge.yml` 2026-12-25)
- **Amends:** [ADR-0002](0002-zero-dependency-policy.md) (the CI rule)

## Context

StoneSongInn keeps its CI in one repository,
[StoneSongInn/workflows](https://github.com/StoneSongInn/workflows), and its
ADR-0001 asks every repository to use it. ADR-0002 allows only official
`actions/*` actions here, which would rule that out.

## Decision

- Reusable workflows from `StoneSongInn/workflows` are first-party code and are
  allowed, pinned to a full commit SHA like any action.
- The rest of ADR-0002 applies to what those workflows run: only `actions/*`
  actions, and no third-party tools.
- This repository may use `standards.yml`, `make.yml` (with `uv` off),
  `release.yml` (with `uv` off), `wiki.yml`, `triage.yml`, `milestone.yml` and
  `automerge.yml`.
- It does not use `security.yml`, which runs third-party scanners.

## Consequences

- CI is maintained in one place, and `make all` still runs the same checks locally.
- Reviewing an update to the pinned commit includes checking that the workflows
  used here still run no third-party code.
- zizmor and CodeQL do not scan this repository. Using them needs another ADR.
