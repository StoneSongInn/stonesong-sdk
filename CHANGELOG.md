# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.4.0] - 2026-12-25

### Added

- `spec/characters.md`: how a fifth edition character's choices become the
  numbers on its sheet, with test cases that Tome and scribe run. The
  libraries don't implement it yet.
- ADR-0012: game rules live in this project, player characters included.
- The JavaScript library as one script, `stonesong-sdk.js`, for pages that
  can't load modules: it defines `StoneSongSDK`. Built by `tools/build_js.py`
  (`make dist`) and attached to each release with its SHA-256. The JavaScript
  tests also run against it.

## [0.3.0] - 2026-12-13

### Changed

- The project is now stonesong-sdk, at https://github.com/StoneSongInn/stonesong-sdk.
  The Python package is `stonesong_sdk` (distribution `stonesong-sdk`), the Go
  module is `github.com/StoneSongInn/stonesong-sdk/go` (root package
  `stonesongsdk`), the JavaScript package is `stonesong-sdk`, the configuration
  file is `stonesong-sdk.json`, the environment variable is
  `STONESONG_SDK_RULESET`, and the stylesheet is `web/css/stonesong-sdk.css`.

## [0.2.0] - 2026-12-13

### Added

- Save actions: the target makes a saving throw against a DC from the actor's
  stats, taking full damage on a failure and half or none on a success.
- Conditions as ruleset data, with included conditions, blocking tags,
  modifiers on the unit, and incoming modifiers on attacks against it; units
  gain `add_condition`, `remove_condition`, `active_conditions`, and
  `effective_tags`. Actions can add conditions when they land.
- `take_damage` accepts tags and a random source; intake hooks can make checks,
  listed in the intake result's `checks`.
- `srd52` 0.2.0: the fourteen SRD conditions (Exhaustion excepted), automatic
  failures and automatic critical hits, condition immunities, Undead
  Fortitude, and the Giant Centipede and Ice Mephit.
- The `unknown_condition` error code.

### Changed

- The intake result has `checks`, the action result `conditions`, and
  normalized templates and serialized units `conditions`.

## [0.1.0] - 2026-12-13

### Added

- Repository scaffolding: Python, Go, and JavaScript packages, CI, policy
  checks, contribution guidelines, and architecture decision records.
- Wiki source in `wiki/` with a publishing script, agent-facing `USAGE.md`
  files and `CLAUDE.md`, and development skills in `.claude/skills/`.
- Legal notice (`LEGAL.md` and the wiki's Legal page) describing license,
  attribution, and trademark compliance for each supported game system, and a
  policy checks requiring `ATTRIBUTION.md` in every ruleset folder and keeping
  publisher trademarks out of everything except the legal notices. The fifth
  edition ruleset is `srd52`, based on the System Reference Document 5.2.1.
- Specification v0: deterministic random generator (`spec/rng.md`), expression
  language for dice notation and formulas (`spec/expressions.md`, grammar,
  RollResult schema), and conformance vectors with their generator and
  reference implementation. ADR-0004 and ADR-0005 record the generator and
  integer-arithmetic decisions. New wiki page: Dice Notation.
- Random number generation (`rng`) and dice notation and formulas (`dice`) in
  Python, Go, and JavaScript, passing every conformance vector: seedable
  `Xoshiro128StarStar`, `SystemRandom`, `Expression` (parse once, evaluate
  many), `roll`, and immutable `RollResult` values. Errors share one code set
  (`SpecError` / `specerr.Error`).
- Engine (`spec/engine.md`, ADR-0006) in Python, Go, and JavaScript:
  modifiers with phased operations, name or tag targets, and non-stacking
  groups; stat blocks with formulas; clamped resources; checks resolved as one
  combined roll; and a build/modify/roll/evaluate/finalize pipeline with
  ordered hooks for rulesets. Spec errors now carry a `subject`. New wiki page:
  Modifiers and Checks.
- Typed modifier targets: `ModifierTarget` (`named`/`tagged`/`parse`; Go
  `Named`/`Tagged`/`ParseTarget`) replaces `"#tag"` strings in code. The
  serialized form is unchanged. Enum parameters are typed as the enum in
  Python and as unions of their values in JavaScript JSDoc.
- Units (`spec/units.md`) and rulesets (`spec/rulesets.md`, ADR-0007) in
  Python, Go, and JavaScript: unit templates with resource bounds computed from
  stats and named checks; units that resolve before every operation; ruleset
  documents that compose through `extends` and overlays, with hook installers;
  a registry; configuration from code, `TABLETOPSDK_RULESET`, or
  `tabletopsdk.json`; and the empty `core` ruleset, bundled into each package by
  `make bundle`. New wiki page: Units and Rulesets.
- Actions and damage (ADR-0008) in Python, Go, and JavaScript: `tag`
  modifiers that mark rolls for ruleset hooks; dice transforms (`scale_dice`,
  `replace_dice`); typed damage rolls with a damage pipeline; resource starting
  amounts (`initial`); unit actions against a target, with `vs.<tag>` check
  tags and damage parts conditional on a result tag; taking damage through an
  intake pipeline that spends buffer resources first; and ready-made units in
  ruleset documents.
- The fifth edition ruleset `srd52` (SRD 5.2.1, CC-BY-4.0) in Python, Go, and
  JavaScript: abilities, proficiency, saving throws, all eighteen skills with
  Expertise, Armor Class, Initiative, hit points and temporary hit points;
  hooks for advantage and disadvantage, natural 20 and 1 on attack rolls,
  critical hits, and resistance, vulnerability, and immunity; and five
  ready-made monsters. New wiki page: Fifth Edition.
- HTML rendering in JavaScript (`tabletopsdk/html`, ADR-0009): escaped
  element trees with string (`toHTML`) and DOM (`toDOM`) output, renderers for
  rolls, checks, damage, damage taken, actions, and stat blocks (layouts as
  data, with an `srd52` layout); the shared stylesheet
  `web/css/tabletopsdk.css`; and dice roller and stat block demo pages under a
  strict Content-Security-Policy, now enforced by `make check`. New wiki page:
  Web Pages.

[Unreleased]: https://github.com/StoneSongInn/stonesong-sdk/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/StoneSongInn/stonesong-sdk/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/StoneSongInn/stonesong-sdk/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/StoneSongInn/stonesong-sdk/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/StoneSongInn/stonesong-sdk/releases/tag/v0.1.0
