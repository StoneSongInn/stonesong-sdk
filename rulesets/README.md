# Rulesets

Ruleset definitions as JSON data, shared by every language implementation.
Behavior that can be expressed as data (attributes, skills, damage types,
conditions, and formulas such as ability modifiers) lives here rather than in
code.

Each ruleset is a folder `rulesets/<id>/` holding `ruleset.json` (the document
format is in [`spec/rulesets.md`](../spec/rulesets.md)) and `ATTRIBUTION.md`
(required; see `LEGAL.md`). `make bundle` copies both into every language's
package; `make check` fails if the copies are stale. Hooks, for rules that data
cannot express, are code in each language under the ruleset's id, pinned by
vectors in `spec/conformance/rulesets/`.

| Ruleset | Status  | Description                                                        |
|---------|---------|--------------------------------------------------------------------|
| `core`  | Bundled | Empty: no stats, resources, checks, or hooks. The default, and a root other rulesets may extend |
| `srd52` | Bundled | Fifth edition rules from the System Reference Document 5.2.1 (CC-BY-4.0): template, four hooks, five ready-made monsters; see `spec/srd52.md` and `LEGAL.md` |
