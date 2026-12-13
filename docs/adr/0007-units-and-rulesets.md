# ADR-0007: Units built from templates; rulesets as composable, bundled data

- **Status:** Accepted
- **Date:** 2026-12-12

## Context

Milestone M4 adds units (layer 3) and rulesets (layer 4). Per ADR-0001, units
must stay game-agnostic and must not depend on rulesets, rules should be data
wherever possible, and every behavior must be identical across Python, Go, and
JavaScript. Rulesets must be selectable by configuration, stackable (overlays),
and usable from all three languages without each one reading files from the
repository at runtime: the Go module cannot embed files outside `go/`, the
Python package does not include the repository root, and the JavaScript core
must run in browsers.

## Decision

1. **Units are built from templates.** A *unit template* (default stats,
   resource definitions, check definitions) is a layer 3 type. A unit is its
   template plus its own data (stats that add to or replace the template's,
   resource amounts, modifiers). Rulesets produce templates; units never refer
   to rulesets.
2. **Derived values are formulas over stats.** Resource bounds are dice-free
   expressions evaluated against the unit's resolved stats, recomputed on every
   operation, with the current amount clamped and kept.
3. **Checks are named definitions.** A template defines checks by name (roll,
   tags, comparator); a unit's check combines the definition, the unit's stats
   as variables, and the unit's modifiers, and resolves through the unit's
   pipeline. No templating of check definitions in v0: a ruleset lists each
   check (for example one per ability).
4. **Rulesets are documents that compose.** A ruleset document has metadata
   (including an SPDX `license`), an optional `extends`, and template entries.
   A configuration names a base and overlays; composition orders their
   ancestry, merges entries by name (later replaces earlier), and applies each
   ruleset's optional hook installer in the same order. Overlays are ordinary
   rulesets.
5. **Bundled data is generated, not shared at runtime.** `rulesets/<id>/` is
   the single source. A stdlib generator copies each document and its
   `ATTRIBUTION.md` into the Python package, the Go module (embedded with
   `embed`), and the JavaScript package (as modules exporting frozen objects,
   so no JSON import attributes or file access are needed). `make check`
   verifies the copies, as it does conformance vectors.
6. **Configuration precedence** is explicit configuration, then
   `STONESONG_SDK_RULESET`, then `./stonesong-sdk.json`, then `core`. Resolution is
   a pure function so it is testable in every language; reading the
   environment and file is a thin helper in Python and Go only.
7. **`core` is empty.** It has metadata and no stats, resources, checks, or
   hooks: the default when nothing is configured, and the root other rulesets
   may extend. Tests use their own fixtures.

## Consequences

- Units, and any tool built only on units and templates, work with no ruleset.
- Most game content (srd52 in M5) is data; hooks are needed only for rules that
  change how checks resolve. Each bundled ruleset's hooks are pinned by
  conformance vectors, closing the gap ADR-0006 noted.
- Bundled copies make the repository larger and must be regenerated when a
  ruleset changes; the check makes forgetting impossible to merge. Attribution
  files travel with the data, as CC-BY-4.0 requires.
- Composition replaces whole entries, so an overlay cannot change one field of
  a stat without restating it. Finer merging can be added later without
  breaking documents.
- Unit tags do not take part in modifier matching. Rules like "+1 against
  undead" need the target's tags in the check, which is deferred until targeted
  actions (attacks) are designed in M5.
