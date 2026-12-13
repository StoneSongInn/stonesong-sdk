# Expressions: dice notation and formulas

Status: v0 (draft). Grammar: [`grammar/expression.ebnf`](grammar/expression.ebnf).
Conformance vectors: [`conformance/dice/`](conformance/dice/).

One expression language serves two purposes:

- **Dice notation** entered by players and tools: `1d20 + 5`, `4d6kh3`, `d%`.
- **Formulas** in ruleset data: `(score - 10) / 2`, `max(1, level / 2)`.

A formula is an expression that refers to variables. There is no separate
formula grammar.

## Values

All values are integers. There are no fractions, decimals, or booleans.
Every intermediate and final value must lie in `[-(2^53 - 1), 2^53 - 1]`, the
range JavaScript represents exactly; otherwise evaluation fails with
`overflow`. See [ADR-0005](../docs/adr/0005-integer-expressions.md).

## Syntax summary

| Form             | Example        | Meaning                                                        |
|------------------|----------------|----------------------------------------------------------------|
| Integer          | `5`            | A non-negative integer literal (leading zeros allowed)         |
| Dice             | `3d6`, `d20`   | Roll *count* dice with *sides* faces; count defaults to 1      |
| Percentile       | `d%`, `2d%`    | Same as `d100`                                                 |
| Keep highest     | `4d6kh3`       | Keep the highest 3 dice; `k3` is shorthand for `kh3`           |
| Keep lowest      | `2d20kl1`      | Keep the lowest 1 die                                          |
| Drop highest     | `4d6dh1`       | Drop the highest 1 die                                         |
| Drop lowest      | `4d6dl1`       | Drop the lowest 1 die                                          |
| Selector count   | `2d20kh`       | Omitted selector count means 1                                 |
| Arithmetic       | `+ - * /`      | `*` and `/` bind tighter than `+` and `-`; all left-associative |
| Unary sign       | `-3`, `+3`     | Binds tighter than `*` and `/`                                 |
| Grouping         | `(1 + 2) * 3`  | Parentheses                                                    |
| Variable         | `score`, `ability.str` | Value supplied by the caller at evaluation              |
| Function         | `max(1, x)`    | Built-in function call                                         |

Dice and selectors are case-insensitive (`2D6KH1`). Variables and function names
are lowercase. Whitespace may appear between tokens but not inside one
(`2d6 + 1` is valid; `2 d6` is not).

### Lexing words

A *word* is a maximal run of `[A-Za-z0-9_.%]`. A word is classified, in this
order, as an integer, dice, or identifier; a word that is none of these is an
`invalid_token` error. Consequences:

- `d6` is always dice, never a variable; `dex` and `d6_bonus` are variables.
- `1.5` is an `invalid_token` (there are no decimals).
- `2d6+1` lexes as `2d6`, `+`, `1`, because `+` is not a word character.

## Semantics

### Operators

| Operator | Result                                                                |
|----------|-----------------------------------------------------------------------|
| `a + b`, `a - b`, `a * b` | Integer arithmetic                                   |
| `a / b`  | Division **rounded down** (toward negative infinity): `7 / 2 = 3`, `-7 / 2 = -4`. Fails with `division_by_zero` when `b = 0`. |
| `-a`, `+a` | Negation, identity                                                  |

Rounding down matches the convention of most tabletop games, so a formula such
as `(score - 10) / 2` needs no explicit rounding.

### Functions

| Function            | Result                                         |
|---------------------|------------------------------------------------|
| `min(a, b, ...)`    | Smallest argument; one or more arguments       |
| `max(a, b, ...)`    | Largest argument; one or more arguments        |
| `abs(a)`            | Absolute value; exactly one argument           |
| `clamp(x, lo, hi)`  | `max(lo, min(x, hi))`; exactly three arguments |

Function names are reserved: they cannot be used as variables. Any other
identifier followed by `(` is an `unknown_function` error.

### Variables

Evaluation takes an optional map from identifier to integer. A variable missing
from the map fails with `unknown_variable`. Values must be integers within
`[-(2^53 - 1), 2^53 - 1]`; implementations reject any other value with
`invalid_variable`, which has no position, before evaluating anything. Dice notation from players usually
has no variables.

### Dice

A dice term rolls `count` dice in order, each with
`int_between(1, sides)` from the [random source](rng.md). Its value is the sum
of the kept dice.

Selectors choose which dice are kept:

- `kh n` keeps the `n` highest; `kl n` keeps the `n` lowest.
- `dh n` is equivalent to `kl (count - n)`; `dl n` to `kh (count - n)`.
- Ties are broken by roll order: among equal values, the die rolled **earlier**
  is preferred for keeping. Precisely, for "keep highest" sort the dice by
  value descending, then by roll index ascending, and keep the first `n`; for
  "keep lowest" sort by value ascending, then by roll index ascending.

### Evaluation order

Evaluation is depth-first and left to right in source order: the left operand
before the right, function arguments from first to last. Dice are therefore
rolled in the order their terms appear. This order is part of the contract,
because it determines which random values each die receives.

## Limits

| Limit                           | Bound                  | Error                       |
|---------------------------------|------------------------|-----------------------------|
| Expression length               | 1000 characters        | `expression_too_long`       |
| Integer literal                 | `<= 2^53 - 1`          | `number_out_of_range`       |
| Dice count                      | `1..1000`              | `dice_count_out_of_range`   |
| Dice sides                      | `1..1000000`           | `dice_sides_out_of_range`   |
| Keep count (`kh`, `kl`, `k`)    | `1..count`             | `selector_count_out_of_range` |
| Drop count (`dh`, `dl`)         | `1..count - 1`         | `selector_count_out_of_range` |

## Errors

Errors carry a `code` and a `position`: the zero-based character offset in the
expression (ASCII, so characters and bytes coincide). Implementations may add a
human-readable message; conformance tests compare only `code` and `position`.

### Parse errors

Detected before any dice are rolled.

| Code                         | Position                                               |
|------------------------------|--------------------------------------------------------|
| `unexpected_character`       | The first non-ASCII character, or an ASCII character not valid in any token |
| `expression_too_long`        | `1000`                                                 |
| `empty_expression`           | `0` (input is empty or whitespace only)                |
| `invalid_token`              | Start of the word                                      |
| `number_out_of_range`        | Start of the integer                                   |
| `dice_count_out_of_range`    | Start of the dice word                                 |
| `dice_sides_out_of_range`    | Start of the dice word                                 |
| `selector_count_out_of_range`| Start of the dice word                                 |
| `unknown_function`           | Start of the function name                             |
| `wrong_argument_count`       | Start of the function name                             |
| `reserved_name`              | Start of a function name used as a variable            |
| `unexpected_token`           | Start of the token that cannot appear there            |
| `unexpected_end`             | Length of the expression                               |

Checks run in this order, and the first error found is reported:

1. **ASCII.** The first non-ASCII character is an `unexpected_character`. This
   runs before the length check because languages measure non-ASCII string
   length differently (code points, bytes, or UTF-16 units); once the input is
   known to be ASCII, all three agree.
2. **Length.** More than 1000 characters is `expression_too_long`.
3. **Lexing**, left to right.
4. **Parsing**, left to right. An unknown function name is
reported as soon as it is read; the argument count is checked after the closing
parenthesis, so an error inside the arguments is reported first.

### Evaluation errors

| Code                | Position                                                  |
|---------------------|-----------------------------------------------------------|
| `unknown_variable`  | Start of the identifier                                   |
| `division_by_zero`  | Position of the `/` operator                              |
| `overflow`          | Position of the operator or function whose result is out of range; for a dice term, the start of the term |

Evaluation stops at the first error. Dice rolled before the error have
consumed random values.

## Canonical form

Every expression has a canonical text form, used by conformance vectors to
check parse structure:

- Integers in decimal without leading zeros.
- Dice as `{count}d{sides}`, with the count always present, `%` written as
  `100`, lowercase, `k` written as `kh`, and the selector count always present:
  `d%` becomes `1d100`, `2D20K` becomes `2d20kh1`.
- Binary operations fully parenthesized with single spaces: `(a + b)`.
- Unary operations parenthesized: `(-a)`, `(+a)`.
- Calls as `name(a, b)`; identifiers unchanged.

Example: `-2d6 + 3*4` becomes `((-2d6) + (3 * 4))`.

## Roll result

Evaluating an expression produces a `RollResult`, serialized as described in
[`schemas/roll-result.schema.json`](schemas/roll-result.schema.json):

```json
{
  "expression": "4d6kh3 + 2",
  "total": 15,
  "dice": [
    {
      "notation": "4d6kh3",
      "position": 0,
      "count": 4,
      "sides": 6,
      "selector": { "mode": "keep_highest", "count": 3 },
      "rolls": [
        { "value": 5, "kept": true },
        { "value": 2, "kept": true },
        { "value": 6, "kept": true },
        { "value": 2, "kept": false }
      ],
      "subtotal": 13
    }
  ]
}
```

- `expression` is the input exactly as given.
- `dice` lists every dice term in evaluation order. `notation` is the term's
  canonical form, and `position` is its offset in the input.
- `selector` is `null` when no selector is given. Its `mode` is one of
  `keep_highest`, `keep_lowest`, `drop_highest`, `drop_lowest`, and `count` is
  as written (after defaulting to 1).
- In the example, the two 2s tie for the third-highest place. By the tie rule
  the earlier die (index 1) is kept and the later one (index 3) is dropped.

## Dice transforms

Rulesets sometimes change the dice of an expression, for example rolling a
critical hit's damage dice twice or rolling `2d20kh1` instead of `1d20`. A
**dice transform** maps each dice term, in evaluation order, to a new term
(count, sides, selector) and produces the canonical text of the result, which is
then parsed again, so the limits apply (`dice_count_out_of_range`,
`selector_count_out_of_range`, and so on, positioned in the new text).
Everything else in the expression is unchanged.

Two transforms are provided:

| Transform              | Effect                                                             |
|------------------------|--------------------------------------------------------------------|
| `scale_dice(factor)`   | Multiplies every dice term's count by `factor` (an integer ≥ 1, else `invalid_range`); selectors are unchanged: `1d6 + 2` → `(2d6 + 2)`, `2d20kh1` → `4d20kh1` |
| `replace_dice(index, term)` | Replaces the dice term at zero-based `index` (evaluation order) with `term`, a single dice term in dice notation: `1d20 + 1d20`, 1, `2d20kl1` → `(1d20 + 2d20kl1)`. An index with no dice term, or a `term` that is not exactly one dice term, is `invalid_range` |

The input is parsed first (its own errors are reported as they are), and the
transform's errors have no position. The result is in canonical form even if
nothing changed.

## Implementation notes

- **Floor division.** Python's `//` rounds down. Go's `/` truncates toward zero
  and needs adjusting. In JavaScript, avoid `Math.floor(a / b)` for large
  values, because the floating-point quotient can round to an integer: use
  `r = a % b` (exact for safe integers), `q = (a - r) / b`, then subtract 1
  when `r != 0` and `r` and `b` have opposite signs.
- **Overflow.** Detect it without relying on wraparound. Go: check before
  multiplying (`math/bits` or a division check). JavaScript:
  `Number.isSafeInteger(result)` is false whenever a sum or product of safe
  integers leaves the safe range.
