# Roadmap

Work is organized into milestones, each delivered as one pull request.

| #  | Milestone        | Contents                                                              | Status      |
|----|------------------|-----------------------------------------------------------------------|-------------|
| M0 | Scaffolding      | Repository structure, CI, policy checks, documentation                | Done        |
| M1 | Specification v0 | Random generator algorithm, dice notation grammar, roll result format, first shared test cases | Done |
| M2 | Dice             | Random generator and dice engine in Python, Go, and JavaScript        | Done        |
| M3 | Engine           | Checks, modifiers, stats, resources, and the resolution steps         | Done        |
| M4 | Units and rulesets | Units, ruleset loading and configuration, a minimal `core` ruleset | Done        |
| M5 | Fifth edition (SRD 5.2.1) | Abilities, proficiency, skills, saves, attacks, advantage, critical hits, damage types, sample SRD monsters | Done |
| M6 | Web              | HTML rendering, shared stylesheet, a dice roller and stat block demo  | Done        |
| M7 | Fifth edition: saves and conditions | Actions that call for a saving throw against a DC (with half damage on a success), conditions such as Poisoned and Prone, and monster traits such as Undead Fortitude | Done |
| M8 | Ready for apps   | One JavaScript file that a web page can include, and the rules data of [srd-data](https://github.com/StoneSongInn/srd-data) readable in all three languages | Planned |
| M9 | Player characters | Every number on a character sheet, worked out from the character's choices. The [rules and test cases](https://github.com/StoneSongInn/stonesong-sdk/blob/main/spec/characters.md) are written | Planned |
| M10 | Characters in play | Exhaustion, effects that last a while, casting spells, rests, and the odds of a roll | Planned |
| M11 | Making and levelling characters | A new character from a player's choices, and levelling up | Planned |

M8 to M11 move the rules that [Tome](https://github.com/StoneSongInn/tome) and
scribe have of their own into the SDK, so that both can use it instead.

Ideas for later milestones, not yet scheduled:

- **More monsters** from the SRD 5.2.1, with a script that checks each stat
  block against the SRD text.
- **HTML in Python and Go**, for static site generators.

## Releases

Every release covers all three languages and has the same version number in
each. Changes are listed in the
[changelog](https://github.com/StoneSongInn/stonesong-sdk/blob/main/CHANGELOG.md).

| Version | Date       | Contents |
|---------|------------|----------|
| 0.4.0   | 2026-12-25 | One-script JavaScript build for web pages; the character sheet spec, with shared test cases |
| 0.3.0   | 2026-12-13 | Renamed to stonesong-sdk, in its new home at StoneSongInn/stonesong-sdk |
| 0.2.0   | 2026-12-13 | M7: saving throws against a DC, conditions, Undead Fortitude, two more monsters |
| 0.1.0   | 2026-12-13 | M0 to M6: dice, engine, units, rulesets, fifth edition, web |

Before version 1.0, a new minor version (0.2, 0.3, ...) may change how
existing code is used.
