# Security policy

## Reporting a vulnerability

Please report security issues privately through GitHub's
[private vulnerability reporting](https://github.com/StoneSongInn/stonesong-sdk/security/advisories/new)
rather than opening a public issue. Include steps to reproduce and the affected
language implementation(s).

## Supply-chain posture

This project has no third-party dependencies in any language, including
development tooling. GitHub Actions are pinned to full commit SHAs and run with
read-only permissions. These rules are enforced in CI by
`tools/check_policy.py`. See
[ADR-0002](docs/adr/0002-zero-dependency-policy.md).
