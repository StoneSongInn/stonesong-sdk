# Web

HTML and CSS components and demo pages built on the JavaScript modules in
[`js/`](../js/). There is no build step: pages load ES modules directly.
Rendering is described in `js/USAGE.md` (HTML section) and
[ADR-0009](../docs/adr/0009-html-rendering.md).

| Path | Contents |
|------|----------|
| `css/stonesong-sdk.css` | Component styles for the markup `js/src/html/` produces; theme via custom properties |
| `css/demo.css` | Page layout for the demos only |
| `index.html`, `dice.html`, `statblocks.html` | Demo pages: index, dice roller, srd52 stat blocks and attacks |
| `scripts/` | One module per demo page |

## Page rules (enforced by `make check`)

- Every resource comes from this repository: no CDNs or remote URLs.
- A `Content-Security-Policy` meta tag starting from `default-src 'none'`,
  with no `'unsafe-*'` sources. Pages use
  `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'`.
- No inline `<script>` bodies, `on*=` handlers, or `style=` attributes. Scripts
  are `<script type="module" src="...">`.
- Scripts render data with `js/src/html/` (`toDOM`) or `textContent`, never
  `innerHTML`.

## Viewing locally

Browsers require a web server (ES modules do not load from `file://` URLs).
From the repository root:

```sh
python3 -m http.server
```

Then open <http://localhost:8000/web/>.

## Class reference (the styling contract)

Every class the renderers emit. Renaming one is a breaking change.

| Class | Element | Meaning |
|-------|---------|---------|
| `tt-roll` | `div` | A roll: optional `tt-label`, `tt-expression`, `tt-dice`, `tt-total` |
| `tt-label` | `span` | Caption (check or resource name) |
| `tt-expression` | `code` | Expression; summarized form when variables are given, full form in `title` |
| `tt-dice` | `span` | All dice terms of a roll |
| `tt-term` | `span` | One dice term; `data-notation`, `title` |
| `tt-die` | `span` | One die, plus `tt-d<sides>`; `tt-dropped` (not kept), `tt-max` (highest face), `tt-min` (a 1) |
| `tt-total` | `output` | A total (roll, damage, or damage taken) |
| `tt-check` | `div` | A check; `tt-success` or `tt-failure` when known; `data-name` |
| `tt-target` | `span` | Comparator and target number, e.g. `≥ 15` |
| `tt-outcome` | `span` | `Success` or `Failure` |
| `tt-tags`, `tt-tag` | `ul`, `li` | Result tags; `data-tag` holds the raw name |
| `tt-damage` | `div` | Damage; `data-name` |
| `tt-parts`, `tt-part` | `ul`, `li` | Damage parts; `data-type` |
| `tt-amount` | `span` | A damage amount |
| `tt-damage-type` | `span` | A damage type name |
| `tt-intake` | `div` | Damage taken |
| `tt-instances`, `tt-instance` | `ul`, `li` | Damage instances; `tt-adjusted` when the amount changed; `data-type` |
| `tt-requested` | `s` | The amount before adjustment |
| `tt-changes`, `tt-change` | `ul`, `li` | Resource changes; `data-resource` |
| `tt-before`, `tt-after` | `span` | Resource amounts before and after |
| `tt-action-result` | `div` | An action: `tt-check`, then `tt-damage` and `tt-intake` when dealt |
| `tt-statblock` | `article` | A stat block; `data-unit` |
| `tt-name` | `h3` | Unit name |
| `tt-subtitle` | `p` | Unit tags line |
| `tt-properties` | `dl` | Label-value pairs (`div` > `dt` + `dd`) |
| `tt-table` | `table` | Stats table (`th scope="row"` labels) |
| `tt-list` | `p` | Labelled list (`strong` label) |
| `tt-actions` | `section` | Actions: `h4`, then `dl` of `tt-action` |
| `tt-action` | `div` | One action (`dt` name, `dd` text); `data-action` |
| `tt-action-check` | `span` | The action's check summary |
| `tt-action-save` | `span` | A save action's save and DC, in place of `tt-action-check`; `data-check` |
| `tt-action-conditions` | `span` | The conditions the action adds |
| `tt-action-hit` | `span` | The action's damage, containing `tt-action-damage` per part (`data-type`) |
