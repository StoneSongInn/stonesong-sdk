# Getting Started

There is nothing to install beyond the language itself, because stonesong-sdk has
no dependencies. Clone the repository and point your project at the folder for
your language.

```sh
git clone https://github.com/StoneSongInn/stonesong-sdk.git
```

Every example below rolls `4d6kh3` (roll four six-sided dice and keep the
highest three) with the seed 7, so you can check that all three languages give
the same answer: **14**. Leave out the seed to get a truly random roll. See
[[Dice Notation]] for everything you can write.

## Python (3.11 or newer)

Add `python/src` to Python's import path:

```sh
PYTHONPATH=path/to/stonesong-sdk/python/src python3
```

```python
from stonesong_sdk.dice import roll
from stonesong_sdk.rng import Xoshiro128StarStar

result = roll("4d6kh3", Xoshiro128StarStar(7))
print(result.total)       # 14
print(result.to_dict())   # every die, and which were kept

print(roll("1d20 + 5").total)   # a random roll
```

## Go (1.22 or newer)

```sh
go get github.com/StoneSongInn/stonesong-sdk/go
```

```go
import (
	"fmt"

	"github.com/StoneSongInn/stonesong-sdk/go/dice"
	"github.com/StoneSongInn/stonesong-sdk/go/rng"
)

result, err := dice.Roll("4d6kh3", rng.NewXoshiro128StarStar(7), nil)
if err != nil {
	// err explains what is wrong with the expression and where
}
fmt.Println(result.Total) // 14
```

Pass `nil` instead of a generator for a random roll.

## JavaScript in a web page

JavaScript runs in two places: in a **web browser** and in **Node** (JavaScript
on your computer, like Python). stonesong-sdk works in both.

Browsers can load JavaScript files directly using *ES modules*: a
`<script type="module">` tag can `import` from other files. No build tools
are needed.

```html
<p id="out"></p>
<script type="module">
  import { roll } from "./stonesong-sdk/js/src/index.js";
  document.querySelector("#out").textContent = "You rolled " + roll("4d6kh3").total;
</script>
```

For security reasons, browsers refuse to load modules from a page opened
directly from disk (a `file://` address). Serve the folder with Python's
built-in web server instead:

```sh
python3 -m http.server
# then open http://localhost:8000/ in a browser
```

A page that has to work from disk, or whose security policy allows only
scripts written into the page, can use the one-file build instead. Each
release has `stonesong-sdk.js` attached (or run `make dist`). It is an ordinary
script that defines `StoneSongSDK`, with everything the modules export:

```html
<script src="stonesong-sdk.js"></script>  <!-- or paste its text inside <script> -->
<script>
  document.querySelector("#out").textContent = "You rolled " + StoneSongSDK.roll("4d6kh3").total;
</script>
```

It leaves out the HTML module.

To show whole results (dice, checks, attacks, and stat blocks) as styled page
elements, see [[Web Pages]].

## JavaScript in Node (22 or newer)

```js
import { roll, Xoshiro128StarStar } from "./stonesong-sdk/js/src/index.js";

console.log(roll("4d6kh3", new Xoshiro128StarStar(7)).total); // 14
```

## Formulas with values

Expressions can use named values, which is how rulesets describe rules such as
an ability modifier. Parse the expression once, then evaluate it as often as
you like:

```python
from stonesong_sdk.dice import Expression

modifier = Expression.parse("(score - 10) / 2")
print(modifier.evaluate(variables={"score": 15}).total)   # 2
print(modifier.evaluate(variables={"score": 8}).total)    # -1
```

## When something is wrong

A mistake in an expression produces an error with a code and a position, for
example `unexpected end at position 3` for `1 +`. The codes are the same in
every language.

## Generating HTML

A planned `html` module will turn game data (a monster, a character) into HTML,
in two ways:

- **As text**, for writing static pages or printable sheets. All values are
  *escaped*, meaning characters such as `<` are converted so that a name like
  `<script>` is shown as text instead of running as code.
- **As live page elements**, for interactive pages in a browser.

Both produce the same markup, styled by one shared stylesheet.
