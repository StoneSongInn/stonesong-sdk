# Modifiers and Checks

The *engine* is the part of stonesong-sdk that handles what almost every tabletop
game has in common: bonuses and penalties, character numbers that depend on
each other, things like hit points that go up and down, and rolling against a
target number. It doesn't know any particular game's rules; rulesets supply
those. The precise rules are in the
[engine specification](https://github.com/StoneSongInn/stonesong-sdk/blob/main/spec/engine.md).

## Modifiers

A *modifier* changes a number and remembers why. "+2 from a magic ring",
"+1d4 from a blessing", and "your speed is halved" are all modifiers.

| Part        | Example         | Meaning                                                     |
|-------------|-----------------|-------------------------------------------------------------|
| id          | `ring`          | A short name, shown in results                              |
| target      | `armor_class`   | What it changes, by name, or every number with a tag: `#attack` |
| operation   | `add`           | How it changes it (see below)                               |
| value       | `2`, `1d4`      | By how much; can be a formula like `ability.str_mod`        |
| group       | `protection`    | Optional: modifiers in the same group don't stack           |
| priority    | `1`             | Optional: which one wins when only one can apply            |

### The order things happen in

Modifiers always apply in the same order, whatever order they were listed in:

1. **set**: replace the number entirely ("your Strength becomes 21")
2. **add**: add or subtract ("+2", "-1")
3. **multiply**: for example, double damage
4. **divide**: for example, half damage, rounded down
5. **minimum**: "at least 1"
6. **maximum**: "at most 20"

### Stacking

By default, bonuses add up: two +1 bonuses give +2. When a game says two things
don't stack, give them the same **group**; only the one with the highest
**priority** counts (or the first listed, if they tie). Results show which
modifiers were *applied* and which were *suppressed*, so it's always clear why
a number is what it is.

## Stats

A *stat* is a named number: a score, a bonus, a speed. Some stats are fixed;
others are calculated from other stats with a formula:

```json
{ "stats": {
    "ability.str":     { "base": 15 },
    "ability.str_mod": { "formula": "(ability.str - 10) / 2" }
} }
```

Modifiers flow through formulas: a belt that sets Strength to 21 also changes
the Strength modifier to 5. Stats never involve dice, and a stat can't depend on
itself, directly or in a loop.

## Resources

A *resource* is a number that is spent and restored and stays within limits,
such as hit points or uses of an ability. Spending 20 from 12 hit points stops
at 0, and the result reports both what was asked for and what actually
happened.

## Checks

A *check* is a roll, often against a target number: an attack, a saving throw,
a skill check. The engine:

1. collects the modifiers that apply to the check (by its name or tags);
2. builds **one** roll from the base roll and every added bonus, for example
   `(1d20) + (ability.str_mod) + (1d4)`, so every die appears in the result;
3. applies any multiplying, dividing, or limiting modifiers to the total;
4. compares the total with the target number and reports success and by how
   much it was made or missed.

A modifier that *sets* a check replaces its roll. That is how something like
"roll twice and take the higher" works without the engine knowing about it:
the roll becomes `2d20kh1`.

## How rulesets plug in

Every check passes through five steps, called stages:

```
build -> modify -> roll -> evaluate -> finalize
```

A ruleset can attach small functions, called *hooks*, before or after the
engine's own work at any stage. A ruleset might add bonuses from equipment
during *build*, swap in a special roll during *modify*, or mark a natural 20 as
special during *evaluate*. This keeps game-specific rules out of the engine and
lets optional rules be switched on and off.
