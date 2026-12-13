# Dice Notation

stonesong-sdk reads rolls written in familiar dice shorthand, and uses the same
language for formulas inside rulesets. This page explains what you can write.
The precise rules are in the
[expressions specification](https://github.com/StoneSongInn/stonesong-sdk/blob/main/spec/expressions.md).

> Available in Python, Go, and JavaScript. See [[Getting Started]] for examples.

## Rolling dice

| Write     | Meaning                                              |
|-----------|------------------------------------------------------|
| `d20`     | Roll one twenty-sided die                            |
| `3d6`     | Roll three six-sided dice and add them               |
| `d%`      | Roll a percentile die (1 to 100), the same as `d100` |
| `2d6 + 3` | Roll two six-sided dice and add 3                    |
| `1d8 + 1d6` | Roll both and add them together                    |

Letters can be upper or lower case: `2D6` works too.

## Keeping and dropping dice

Add a *selector* after the dice to keep or drop some of them:

| Write      | Meaning                                    | Common use                         |
|------------|--------------------------------------------|------------------------------------|
| `4d6kh3`   | Roll four, **k**eep the **h**ighest three  | Rolling ability scores             |
| `2d20kh1`  | Roll two, keep the highest one             | Rolling with an advantage          |
| `2d20kl1`  | Roll two, **k**eep the **l**owest one      | Rolling with a disadvantage        |
| `4d6dl1`   | Roll four, **d**rop the **l**owest one     | Same result as `4d6kh3`            |
| `4d6dh1`   | Roll four, **d**rop the **h**ighest one    |                                    |

`k3` is short for `kh3`, and leaving off the number means 1 (`2d20kh`
is `2d20kh1`). When two dice tie, the one rolled first is the one kept.

## Arithmetic

Use `+`, `-`, `*` (multiply), `/` (divide), and parentheses. Multiplication
and division happen before addition and subtraction, as in ordinary math.

Only whole numbers are used. **Division always rounds down**, as most tabletop
games do: `7 / 2` is 3, and `-7 / 2` is -4.

## Formulas

Rulesets use the same notation with named values filled in by the game. For
example, the usual ability modifier formula is:

```
(score - 10) / 2
```

A score of 15 gives 2, and a score of 8 gives -1 (rounded down).

Four functions are available:

| Function           | Result                                  | Example                     |
|--------------------|-----------------------------------------|-----------------------------|
| `min(a, b, ...)`   | The smallest value                      | `min(1d20, 15)`             |
| `max(a, b, ...)`   | The largest value                       | `max(1, level / 2)`         |
| `abs(a)`           | The value without its sign              | `abs(1d6 - 1d6)`            |
| `clamp(x, lo, hi)` | `x`, but no lower than `lo` and no higher than `hi` | `clamp(bonus, 0, 5)` |

## Repeatable rolls

Normally rolls are random. For testing or for replaying a game, a roll can be
given a *seed*, a starting number for the random generator. The same expression
with the same seed always gives the same dice, in every supported language.

## Limits

To keep rolls sensible, an expression can be up to 1000 characters, roll up to
1000 dice per term, and use dice with up to 1,000,000 sides. When something is
wrong, the error says what and where, for example "unexpected end at position 3"
for `1 +`.
