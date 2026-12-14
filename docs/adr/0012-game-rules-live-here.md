# ADR-0012: Game rules live here, player characters included

- **Status:** Accepted
- **Date:** 2026-12-13

## Context

Tome (JavaScript, in a browser) and scribe (Go, on the command line) each have
their own code for the rules of a character sheet: modifiers, Armor Class,
attacks, spell slots, rests, making a character. Neither uses these libraries,
which have no player characters yet. The same rules were written twice, and
some of them wrong.

## Decision

1. **Game rules belong in stonesong-sdk.** Other StoneSongInn projects use the
   libraries for them, and don't keep their own. Screens, files, PDF reading
   and wording stay in those projects.
2. **The libraries get player characters**, in Python, Go and JavaScript. The
   roadmap's milestones M8 to M11 cover what Tome and scribe have now.
3. **The contract comes first.** [`spec/characters.md`](../../spec/characters.md) and its
   vectors are merged before the libraries implement them (milestone M9). This
   is the one exception to changing the spec and all three implementations
   together, and it ends with M9.
4. **Until then, Tome and scribe run the vectors** in their own tests, against a
   copy of the file that they update on purpose. The same tests show that
   nothing changes when a project moves to the library.
5. A project's rule against third-party code doesn't rule out this one:
   stonesong-sdk is first-party code, pinned to a release.

## Consequences

- A rule is written, tested and fixed in one place.
- New rules in Tome or scribe wait for a release here, or start here.
- Rules data has to be readable here, so its format moves from Tome to `spec/`.
- JavaScript needs a build that a page without modules can include, because
  Tome is a single HTML file.
- The names in the contract follow `srd52`, and the generator checks their
  overlap (modifiers, saves, skills, Initiative), so the two can't drift apart.
