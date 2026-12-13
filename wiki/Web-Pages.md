# Web Pages

The JavaScript library can turn rolls, checks, attacks, and stat blocks into
HTML, and the repository ships a stylesheet and two demo pages that use it.
Everything runs in the browser, with no build step and nothing loaded from
other websites.

## Try the demos

From a copy of the repository, start a local web server (browsers will not run
the pages straight from a file):

```sh
python3 -m http.server
```

Then open <http://localhost:8000/web/>.

- **Dice roller:** type any expression from [[Dice Notation]] (`4d6kh3`,
  `1d20 + 5`), optionally with a seed to get the same rolls every time. Every
  die is shown, with dropped dice struck through.
- **Stat blocks:** pick two fifth edition monsters (see [[Fifth Edition]]),
  choose normal, advantage, or disadvantage, and attack. The log shows the
  attack roll, any critical hit, the damage, and the target's hit points, and
  the stat blocks update as hit points change.

## Use it in your own page

Import the HTML module next to the rest of the library and turn a result into
page elements:

```js
import { defaultRegistry } from "./js/src/index.js";
import { LAYOUTS, renderAction, renderStatBlock, toDOM } from "./js/src/html/index.js";

const ruleset = defaultRegistry().compose("srd52");
const goblin = ruleset.unit("goblin_warrior", "goblin");
const guard = ruleset.unit("guard", "guard");

document.querySelector("#block").replaceChildren(toDOM(renderStatBlock(goblin, LAYOUTS.srd52)));
const result = goblin.act("scimitar", guard);
document.querySelector("#log").append(toDOM(renderAction(result, { variables: goblin.variables() })));
```

Link `web/css/stonesong-sdk.css` for the styling. To produce an HTML string
instead (for example, in Node to write a static page), use `toHTML` in place of
`toDOM`.

## Styling

Every element the library produces has a class starting with `tt-` (for
example `tt-statblock` or `tt-die`). The stylesheet uses a handful of color
and font settings that you can override to match your site, and it follows
the reader's light or dark preference. The full list of classes is in
[web/README.md](https://github.com/StoneSongInn/stonesong-sdk/blob/main/web/README.md).

## Safe by design

Anything shown, from a monster's name to text a user typed, is treated as
plain text, never as markup, so it cannot inject HTML or scripts into your
page. The demo pages also declare a strict security policy that blocks scripts
from anywhere but the site itself.

## Stat blocks for other games

What a stat block shows (which numbers, in what order, under which headings)
is described by a *layout*: plain data, not code. The fifth edition layout is
built in. Without a layout, a stat block simply lists every stat and resource,
and a new ruleset can supply its own layout.
