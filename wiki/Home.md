# stonesong-sdk

**stonesong-sdk** is a toolkit for building software for tabletop role-playing
games: dice rollers, character sheets, encounter tools, stat block generators,
and more. The same toolkit is available in **Python**, **Go**, and
**JavaScript**, and they all behave identically.

> **Status:** early development. Dice, formulas, modifiers, stats, checks,
> units, rulesets, and the fifth edition rules (SRD 5.2.1) work in all three
> languages, and JavaScript renders them as web pages. The current version is
> 0.3.0. See the [[Roadmap]].

## Why this exists

Most RPG tools reinvent the same pieces: rolling dice, tracking hit points,
applying modifiers, following a ruleset. stonesong-sdk builds those pieces once,
carefully, so new tools can be assembled from them.

## Core ideas

- **Everything starts with a roll.** The foundation is a general dice engine
  that knows nothing about any particular game.
- **Rules are layered on top.** A ruleset such as fifth edition adds its
  rules (ability modifiers, advantage, critical hits) on top of the dice
  engine, mostly as data rather than code.
- **Pick a ruleset with a setting.** Switching rulesets, or adding optional
  rules, is a configuration change.
- **Three languages, one behavior.** A shared specification and shared tests
  guarantee that Python, Go, and JavaScript agree, down to the exact result of
  a seeded die roll.
- **No third-party code.** Only each language's built-in libraries are used,
  which keeps the project safe from supply-chain attacks.

## Where to go next

| If you want to...                        | Read                          |
|------------------------------------------|-------------------------------|
| Use the toolkit in a project             | [[Getting Started]]           |
| Understand how it is put together        | [[Architecture]]              |
| Write dice rolls and formulas            | [[Dice Notation]]             |
| Use bonuses, stats, and checks           | [[Modifiers and Checks]]      |
| Build creatures and choose a ruleset     | [[Units and Rulesets]]        |
| Play by the fifth edition rules          | [[Fifth Edition]]             |
| Show rolls and stat blocks on a web page | [[Web Pages]]                 |
| Learn why there are no dependencies      | [[Security and Dependencies]] |
| Help build it                            | [[Contributing]]              |
| See what is planned                      | [[Roadmap]]                   |
| Look up a term                           | [[Glossary]]                  |
| Understand licensing and game content    | [[Legal]]                     |
