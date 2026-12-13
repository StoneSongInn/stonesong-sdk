# stonesong-sdk

A monorepo of computational tools for tabletop role-playing games, with
matching implementations in **Python**, **Go**, and **JavaScript** (browser and
Node), plus HTML/CSS components for rendering game data.

> **Status:** early development, version 0.3.0. APIs may change before 1.0.

**Documentation for people is in the [wiki](https://github.com/StoneSongInn/stonesong-sdk/wiki):**
getting started, architecture, and the roadmap. Files in this repository are
precise references for developers and coding agents.

## Design at a glance

- **Rolls first.** Everything is built up from a generic, seedable dice engine.
  Game-specific behavior is layered on top, never baked into the core.
- **Rulesets are configuration.** A ruleset (starting with fifth edition, via SRD 5.2.1) is selected
  at load time and is defined as much as possible by shared JSON data, so the
  same rules drive every language.
- **One contract, three languages.** The language-neutral specification in
  [`spec/`](spec/) (schemas, grammar, and shared conformance test vectors) is
  the source of truth. Each implementation must pass the same vectors, and a
  seeded roll produces identical results in every language.
- **Zero dependencies.** Only the standard library of each language is used, at
  runtime *and* in tooling. See [ADR-0002](docs/adr/0002-zero-dependency-policy.md).

```
L0  rng        seedable random source (identical across languages)
L1  dice       dice notation -> expression tree -> roll result
L2  engine     checks, modifiers, stats, resources, resolution pipeline
L3  units      unit -> creature -> character / monster
L4  rulesets   ruleset interface, registry, configuration (core, srd52)
L5  overlays   optional and homebrew rules stacked on a ruleset
```

See [docs/architecture.md](docs/architecture.md) for details.

## Repository layout

| Path         | Contents                                                     |
|--------------|--------------------------------------------------------------|
| `spec/`      | Language-neutral contracts and conformance test vectors      |
| `rulesets/`  | Ruleset data shared by all languages                         |
| `python/`    | Python package `stonesong-sdk` (Python >= 3.11)                |
| `go/`        | Go module `github.com/StoneSongInn/stonesong-sdk/go` (Go >= 1.22)  |
| `js/`        | JavaScript ES modules for browsers and Node (Node >= 22)     |
| `web/`       | HTML/CSS components and demo pages                           |
| `docs/`      | Architecture notes and decision records (ADRs)               |
| `wiki/`      | Source of the GitHub wiki (published with `make wiki-publish`) |
| `tools/`     | Repository maintenance scripts (stdlib Python)               |
| `.claude/skills/` | Development workflows for coding agents                 |

## Development

Requires Python, Go, Node, and `make`. No packages need to be installed.

```sh
make test     # run every language's test suite
make lint     # syntax and static checks (compileall, go vet, gofmt, node --check)
make check    # repository policy checks (zero dependencies, versions, pinning)
make all      # all of the above
```

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

## Legal

stonesong-sdk makes every reasonable effort to comply fully with the license,
trademark, and attribution terms of each game system it supports. Game content
is included only from openly licensed sources (for fifth edition, the System
Reference Document 5.2.1 under CC-BY-4.0), each ruleset carries its required
attribution, and ruleset data keeps its source license. The code is released
under the [MIT License](LICENSE). This project is independent and is not
affiliated with or endorsed by any game publisher. See [LEGAL.md](LEGAL.md) for
the full notice.
