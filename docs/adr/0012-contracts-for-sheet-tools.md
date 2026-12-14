# ADR-0012: Contracts for tools outside this repository

- **Status:** Proposed
- **Date:** 2026-12-13

## Context

Tome (JavaScript, in a browser) and scribe (Go, on the command line) both work
out a character sheet's numbers from a character's choices. Neither uses these
libraries, which have no player characters yet. Nothing made the two agree on
the rules, and comparing them with each other can't show a mistake they share.

The contribution rules ask for every contract to be implemented in all three
languages in the same change. Player characters in three languages would be a
milestone of its own.

## Decision

1. `spec/` may hold a contract that tools in other StoneSongInn repositories
   implement and the libraries here don't. The document says so at the top.
2. [`spec/characters.md`](../../spec/characters.md) is the first. Its vectors are in
   `spec/conformance/characters/`.
3. Such vectors follow the same rules as the others: they are generated from a
   reference implementation in `tools/`, and the numbers a case is about are
   written by hand and checked against it.
4. Each tool keeps a copy of the vector file, runs every case in its own tests,
   and updates the copy on purpose.
5. If the libraries gain player characters, they implement this contract, and
   rule 1 stops applying to it.

## Consequences

- A rules mistake in one tool fails that tool's own tests.
- The names in the contract follow `srd52`, and the generator checks its
  overlap with that ruleset (modifiers, saves, skills, Initiative), so the two
  can't drift apart.
- Nothing in this repository runs the contract except its reference, so a
  tool's copy can fall behind. The tools have to check for that.
