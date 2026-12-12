# Web

HTML and CSS components and demo pages built on the JavaScript modules in
[`js/`](../js/). There is no build step: pages load ES modules directly.

Pages must load every resource from this repository (no CDNs) and must declare a
Content-Security-Policy. `make check` enforces both.

To view pages locally, browsers require a web server (ES modules do not load
from `file://` URLs). From the repository root:

```sh
python3 -m http.server
```

Then open <http://localhost:8000/web/>.
