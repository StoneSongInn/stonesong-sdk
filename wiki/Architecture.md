# Architecture

stonesong-sdk is built in layers, like floors of a building. Each layer uses only
the layers beneath it, and the lower floors know nothing about any specific game.

| Layer | Name     | What it does                                                          |
|-------|----------|-----------------------------------------------------------------------|
| 0     | rng      | Produces random numbers, with an option to make them repeatable       |
| 1     | dice     | Reads dice notation such as `2d6+3` and rolls it, recording every die |
| 2     | engine   | General game concepts: checks against a target, modifiers, stats, resources such as hit points |
| 3     | units    | Game entities: creatures, characters, monsters                        |
| 4     | rulesets | A specific game's rules, such as fifth edition, selected by configuration |
| 5     | overlays | Optional or house rules added on top of a ruleset                     |

## Rolls come first

A d20 in the dice layer is just a twenty-sided die. Whether a natural 20 is a
critical hit is a fifth edition rule, so it is defined in that ruleset, not in the dice
layer. Keeping the foundation generic lets the same engine serve any game.

## How rules plug in

When something is resolved (an attack, a saving throw, a skill check), it passes
through a fixed sequence of steps:

```
build -> modify -> roll -> evaluate -> finalize
```

A ruleset attaches its rules to those steps. Fifth edition, for example, applies
advantage during *modify* and decides critical hits during *evaluate*. House
rules (overlays) attach to the same steps, so they can be added or removed
without touching anything else.

## Rules as data

As much of each ruleset as possible is written as data files rather than
program code: the list of abilities and skills, damage types, conditions, and
even formulas such as an ability modifier (`(score - 10) / 2`, where division
rounds down; see [[Dice Notation]]). Because
the data is shared, all three languages follow exactly the same rules, and
adding a new game is mostly a matter of writing data.

## Keeping three languages in agreement

A shared specification in the repository describes every behavior once,
together with test cases: "given this input, the answer must be exactly this".
Every language runs the same test cases.

Random numbers need special care. Each language's built-in random generator
produces a different sequence, so stonesong-sdk includes its own generator,
defined precisely in the specification. Given the same starting *seed*, it
produces the same rolls in every language, which makes rolls reproducible and
testable.

## Object-oriented design

The code is organized around objects (dice expressions, modifiers, units,
rulesets) in each language's natural style. Go has no class inheritance, so the
design leans on composition: a unit is built by attaching pieces (stats,
resources, modifiers) rather than through deep family trees of classes.

For the precise technical description, see
[docs/architecture.md](https://github.com/StoneSongInn/stonesong-sdk/blob/main/docs/architecture.md) and the
[decision records](https://github.com/StoneSongInn/stonesong-sdk/blob/main/docs/adr/).
