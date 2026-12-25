# Development tasks for stonesong-sdk. Uses only Python, Go, and Node built-ins.

PYTHON ?= python3
GO     ?= go
NODE   ?= node

export GOTOOLCHAIN := local
export PYTHONDONTWRITEBYTECODE := 1

.PHONY: all test test-py test-go test-js test-bundle dist lint lint-py lint-go lint-js fmt check vectors bundle wiki-diff wiki-publish adr

all: check lint test

test: test-py test-go test-js

test-py:
	cd python && PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -t . -v

test-go:
	cd go && $(GO) test ./...

test-js: test-bundle
	cd js && $(NODE) --test "test/**/*.test.js"

# The JavaScript tests again, against the one-file build (tools/build_js.py).
# html/ isn't in it, and package.test.js and bundle.test.js are about js/src.
BUNDLE_TESTS = $(filter-out test/html.test.js test/package.test.js test/bundle.test.js,$(patsubst js/%,%,$(wildcard js/test/*.test.js)))

test-bundle:
	$(PYTHON) tools/build_js.py build/stonesong-sdk.js
	cd js && STONESONG_SDK_BUNDLE=../build/stonesong-sdk.js $(NODE) --import ./test/bundle/register.js --test $(BUNDLE_TESTS)

# What a release attaches: the one-file build and its SHA-256.
dist:
	$(PYTHON) tools/build_js.py dist/stonesong-sdk.js
	cd dist && sha256sum stonesong-sdk.js > SHA256SUMS

lint: lint-py lint-go lint-js

lint-py:
	$(PYTHON) -m compileall -q python tools

lint-go:
	cd go && $(GO) vet ./...
	@unformatted="$$(cd go && gofmt -l .)"; \
	if [ -n "$$unformatted" ]; then echo "gofmt needed:"; echo "$$unformatted"; exit 1; fi

lint-js:
	@find js web -name '*.js' -not -path '*/node_modules/*' -print0 | xargs -0 -n1 $(NODE) --check

fmt:
	cd go && gofmt -w .

check:
	$(PYTHON) tools/check_policy.py
	$(PYTHON) tools/gen_vectors.py --check
	$(PYTHON) tools/bundle_rulesets.py --check

# Regenerate spec/conformance/ from tools/gen_vectors.py.
vectors:
	$(PYTHON) tools/gen_vectors.py

bundle:
	$(PYTHON) tools/bundle_rulesets.py

wiki-diff:
	$(PYTHON) tools/sync_wiki.py

wiki-publish:
	$(PYTHON) tools/sync_wiki.py --push

# Usage: make adr TITLE="Use a pipeline for check resolution"
adr:
	@test -n "$(TITLE)" || { echo 'usage: make adr TITLE="..."'; exit 2; }
	$(PYTHON) tools/new_adr.py "$(TITLE)"
