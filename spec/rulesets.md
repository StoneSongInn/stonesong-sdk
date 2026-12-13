# Rulesets: documents, composition, registry, and configuration

Status: v0 (draft). Conformance vectors: [`conformance/rulesets/`](conformance/rulesets/).

Rulesets are layer 4: the rules of a particular game, as data wherever
possible. A ruleset provides a [unit template](units.md) and, optionally, code
that adds hooks to the [unit pipelines](units.md#pipelines).
Overlays (layer 5) are rulesets stacked on another. See
[ADR-0007](../docs/adr/0007-units-and-rulesets.md).

## Ruleset documents

Each ruleset is a JSON document, `rulesets/<id>/ruleset.json`:

```json
{
  "id": "core",
  "name": "Core",
  "version": "0.1.0",
  "license": "MIT",
  "extends": null,
  "stats": {},
  "resources": {},
  "checks": {}
}
```

| Field       | Type           | Meaning                                                  |
|-------------|----------------|----------------------------------------------------------|
| `id`        | ruleset id     | Lowercase letters, digits, and `_`, starting with a letter |
| `name`      | string         | Display name                                             |
| `version`   | string         | The ruleset's own version, for display                   |
| `license`   | string         | SPDX identifier of the content's license (`MIT`, `CC-BY-4.0`) |
| `extends`   | ruleset id or `null` | The ruleset this one builds on; optional, default `null` |
| `stats`, `resources`, `checks`, `actions`, `conditions` | | Unit template entries (see [units](units.md)); optional, default `{}` |
| `damage`    | object or `null` | The template's damage entry; optional                  |
| `units`     | map            | Ready-made unit data (for example, monsters), by name, without `id`; optional, default `{}` |

`id`, `name`, `version`, and `license` are required. A missing or ill-typed
field, an invalid id, or an unknown field is `invalid_definition` with the
ruleset's id as subject (no subject if the id is not a string); so is a `units`
key that is not a name or a value that is not an object or has an `id`. The
template entries are then validated as a unit template, with their own
subjects, except that a `damage` entry may name resources, and a condition's
`includes` may name conditions, that the document does not define (they may be
inherited); the composed template checks them. Ready-made unit data is validated against the composed template only
when a unit is created from it.

## Composition

A ruleset in use is a **composition**: an ordered list of ruleset documents
merged into one. A composition is requested as a base ruleset id and a list of
overlay ids. Its components are, in order:

1. the base's ancestors through `extends`, the root first, then the base;
2. for each overlay in order, its ancestors and then itself, skipping any
   ruleset already included.

An id that is not registered is `unknown_ruleset` (subject: the id). A
ruleset that reaches itself through `extends` is `circular_dependency`
(subject: the first id on the cycle that is reached twice).

**Merging.** Starting from an empty template, each component's `stats`,
`resources`, `checks`, `actions`, and `conditions` entries and `units` are
added in component order; an entry replaces any earlier entry with the same name, whole. The last
non-null `damage` entry wins. The merged template is
then validated as a unit template; it is reported in normalized form (see
[units](units.md)), with `units` in name order.

**Hooks.** A composition's pipelines are new check, damage, and intake
pipelines (see [units](units.md#pipelines)) to which each component's hook
installer (if it has one) is applied in component order. Hooks with equal order
therefore run base first, overlays last.

A composition exposes its component ids in order, the merged template, a
pipelines factory (new pipelines each time, so callers may add hooks), and ways
to create units from its template that use its pipelines: from unit data, or
from one of its `units` by id with a new unit id (`unknown_unit`, subject the
id, if there is none).

## Registry

A **registry** maps ruleset ids to definitions: a document plus, optionally, a
hook installer (code, so per language). Registering a document validates it;
registering an id twice is `invalid_definition` (subject: the id). Each
implementation provides a default registry containing the bundled rulesets
(below) and their installers, and lets callers create their own registries or
register additional rulesets.

## Bundled rulesets

The documents in `rulesets/` are the single source. A generator copies each
document and its `ATTRIBUTION.md` into every implementation's package, so the
data ships with the code and needs no file access at runtime; `make check`
fails if a copy is out of date. Hook installers for bundled rulesets live in
each implementation under the ruleset's id. Each bundled ruleset has
conformance vectors pinning its behavior, hooks included, so the three
implementations of its hooks agree.

## Configuration

A configuration selects a composition:

```json
{ "ruleset": "srd52", "overlays": ["flanking"] }
```

`ruleset` is a ruleset id; `overlays` is a list of ruleset ids, optional,
default `[]`. Unknown fields, ill-typed fields, or invalid ids are
`invalid_definition` (subject: `config`).

The effective configuration comes from the first of these sources that is
present:

1. a configuration passed explicitly;
2. the environment variable `STONESONG_SDK_RULESET`: a ruleset id, with no
   overlays (an empty value counts as unset);
3. a `stonesong-sdk.json` file in the current directory, containing a
   configuration;
4. the default, `{ "ruleset": "core", "overlays": [] }`.

Resolving the configuration is a pure function of the three possible inputs
(explicit configuration, environment value, file contents), which every
implementation exposes. Python and Go also provide a helper that reads the
environment and the file; the JavaScript core does not read the host
environment (callers pass those inputs in). Malformed JSON in the file is
`invalid_definition` (subject: `config`). Sources after the first one present are
not read, so a malformed file is ignored when the environment variable is set.

## Errors

These extend the engine's and units' errors.

| Code              | Subject     | When                                             |
|-------------------|-------------|--------------------------------------------------|
| `unknown_ruleset` | ruleset id  | A composition names an unregistered ruleset      |
| `unknown_unit`    | unit id     | No ready-made unit with that id                  |

`invalid_definition` covers malformed documents, duplicate registration, and
bad configuration; `circular_dependency` covers `extends` cycles.

## Conformance vectors

| File                       | Cases                                                      |
|----------------------------|------------------------------------------------------------|
| `rulesets/compose.json`    | documents registered in order + base + overlays → component ids and merged template; or error |
| `rulesets/config.json`     | explicit config, environment value, file text → effective configuration; or error |
| `rulesets/bundled.json`    | composition from the default registry + unit → component ids, template, and resolution |
