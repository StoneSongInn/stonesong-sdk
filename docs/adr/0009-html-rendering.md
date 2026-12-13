# ADR-0009: HTML rendering through safe element trees, in JavaScript only

- **Status:** Accepted
- **Date:** 2026-12-13

## Context

Milestone M6 adds web output: HTML for rolls, checks, actions, and stat blocks,
a shared stylesheet, and demo pages. Rendered values include user input (dice
expressions, names) and ruleset data, so the output must be safe against markup
injection. Pages must run with no build step and no third-party code
(ADR-0002), and stat blocks differ per game, while lower layers know no game
(ADR-0001).

## Decision

1. **JavaScript only.** Rendering lives in `js/src/html/`, exported as the
   `./html` subpath and not from the package root, so the root stays
   host-free. It is not a cross-language contract: nothing in `spec/` changes,
   and Python and Go have no renderers in v0.
2. **Element trees, two outputs.** Renderers return an immutable tree built
   with `h(tag, attributes, ...children)`. `toHTML` serializes it, escaping
   all text and attribute values, and works in any host. `toDOM` builds nodes
   with `createElement`, `setAttribute`, and text nodes, never `innerHTML`.
   There is no raw-markup escape hatch. `<script>`, `<style>`, frames, and
   similar tags are refused, as are `on*` and `style` attributes and
   `javascript:`, `vbscript:`, and `data:` URLs.
3. **Stat block layouts are data.** `renderStatBlock(unit, layout)` knows no
   rules: a layout names stats, resources, tag prefixes, and labels. The
   `srd52` layout ships in `js/src/html/layouts.js`. With no layout, every
   stat and resource is listed.
4. **Classes are the styling contract.** Every class is prefixed `tt-` and
   listed in `web/README.md`. `web/css/stonesong-sdk.css` styles them through
   custom properties (light and dark).
5. **Pages run under a strict Content-Security-Policy.** It starts from
   `default-src 'none'`, with no `'unsafe-*'` sources. Pages have no inline
   scripts, handlers, or style attributes, and load everything from the
   repository. `make check` enforces all of this.

## Consequences

- Rendered output is safe by construction: tests feed hostile text through
  both outputs.
- Other rulesets add a layout (data) instead of renderer code.
- Server-side rendering in Python or Go, if wanted later, would need its own
  ADR. Specifying the element tree and class names would be the starting
  point.
- Tests run `toHTML` in Node. `toDOM` is tested against a minimal document
  stand-in and checked in a real browser by loading the demo pages.
