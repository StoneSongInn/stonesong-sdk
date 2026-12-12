#!/usr/bin/env python3
"""Create the next Architecture Decision Record in ``docs/adr/``.

Usage:
    python3 tools/new_adr.py "Use a pipeline for check resolution"

Prints the path of the new file, which starts with status "Proposed". Uses only
the Python standard library (see ADR-0002).
"""

from __future__ import annotations

import datetime
import pathlib
import re
import sys

ADR_DIR = pathlib.Path(__file__).resolve().parents[1] / "docs" / "adr"

TEMPLATE = """\
# ADR-{number:04d}: {title}

- **Status:** Proposed
- **Date:** {date}

## Context

<!-- What problem or constraint prompts this decision? -->

## Decision

<!-- What is decided? Be specific enough to check compliance. -->

## Consequences

<!-- What becomes easier or harder? What follow-up work does it create? -->
"""


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        print(__doc__, file=sys.stderr)
        return 2
    title = sys.argv[1].strip()

    numbers = [int(m.group(1)) for p in ADR_DIR.glob("*.md") if (m := re.match(r"(\d{4})-", p.name))]
    number = max(numbers, default=0) + 1
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    path = ADR_DIR / f"{number:04d}-{slug}.md"

    path.write_text(
        TEMPLATE.format(number=number, title=title, date=datetime.date.today().isoformat()),
        encoding="utf-8",
    )
    print(path.relative_to(ADR_DIR.parents[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
