# Getting Started

There is nothing to install beyond the language itself, because tabletopsdk has
no dependencies. Clone the repository and point your project at the folder for
your language.

```sh
git clone https://github.com/ashahide/tabletopsdk.git
```

> The toolkit is in early development, so the only thing available today is the
> version number. The examples below show how to load it; they will grow as
> features land.

## Python (3.11 or newer)

Add `python/src` to Python's import path, then import the package:

```sh
PYTHONPATH=path/to/tabletopsdk/python/src python3
```

```python
import tabletopsdk
print(tabletopsdk.__version__)
```

## Go (1.22 or newer)

```sh
go get github.com/ashahide/tabletopsdk/go
```

```go
import "github.com/ashahide/tabletopsdk/go"

fmt.Println(tabletopsdk.Version)
```

## JavaScript in a web page

JavaScript runs in two places: in a **web browser** and in **Node** (JavaScript
on your computer, like Python). tabletopsdk's core works in both.

Browsers can load JavaScript files directly using *ES modules*: a
`<script type="module">` tag can `import` from other files. No build tools
are needed.

```html
<p id="out"></p>
<script type="module">
  import { VERSION } from "./tabletopsdk/js/src/index.js";
  document.querySelector("#out").textContent = "tabletopsdk " + VERSION;
</script>
```

For security reasons, browsers refuse to load modules from a page opened
directly from disk (a `file://` address). Serve the folder with Python's
built-in web server instead:

```sh
python3 -m http.server
# then open http://localhost:8000/ in a browser
```

## JavaScript in Node (22 or newer)

```js
import { VERSION } from "./tabletopsdk/js/src/index.js";
console.log(VERSION);
```

## Generating HTML

A planned `html` module will turn game data (a monster, a character) into HTML,
in two ways:

- **As text**, for writing static pages or printable sheets. All values are
  *escaped*, meaning characters such as `<` are converted so that a name like
  `<script>` is shown as text instead of running as code.
- **As live page elements**, for interactive pages in a browser.

Both produce the same markup, styled by one shared stylesheet.
