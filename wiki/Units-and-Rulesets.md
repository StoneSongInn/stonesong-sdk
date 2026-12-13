# Units and Rulesets

This page covers two things: the creatures and characters you build
(*units*), and how you pick which game's rules apply (*rulesets*). The precise
rules are in the [units specification](https://github.com/StoneSongInn/stonesong-sdk/blob/main/spec/units.md) and the
[rulesets specification](https://github.com/StoneSongInn/stonesong-sdk/blob/main/spec/rulesets.md).

## Units

A *unit* is anything in the game that has numbers: a player character, a
monster, a summoned creature, a vehicle. Every unit starts from a **template**,
which says what every unit of that kind has:

- **stats**, such as ability scores and level, some calculated from others;
- **resources**, such as hit points, whose limits can be formulas ("8 + level
  × 5");
- **checks** it can make, such as initiative, each with its roll;
- **actions** it can take against others, such as a sword attack.

The unit then adds its own details: its actual scores, how many hit points it
has right now, and its modifiers (a magic item, a spell).

```json
{
  "id": "scout",
  "name": "Scout",
  "stats": { "ability.dex": { "base": 16 } },
  "resources": { "hit_points": { "current": 9 } },
  "modifiers": [
    { "id": "boots", "target": "ability.dex", "operation": "add", "value": "2" }
  ]
}
```

### Always up to date

Every time you use a unit (look at it, take damage, make a check), stonesong-sdk
recalculates its stats and limits first. If a modifier lowers a unit's maximum
hit points, its current hit points drop to fit, and they don't come back on
their own when the maximum rises again, just as at the table.

### Making checks

A unit's check combines three things: the check's roll from the template, the
unit's stats as the numbers in the formula, and the unit's modifiers. You can
add one-off bonuses for a single check, and a target number to beat.

### Attacks and other actions

An *action* is something one unit does to another. An attack is the usual
example: the attacker rolls, and the target's Armor Class (or any other stat)
is the number to beat. If the roll succeeds, the action deals its **damage**.

Damage comes in typed parts, such as 1d6 + 2 slashing plus 1d4 fire, and a
part can depend on how the roll went: "plus 1d4 if the attack had advantage".
The attacker's modifiers can change each part, and the target's modifiers can
change the damage it takes. That is how stonesong-sdk models a creature that
takes less damage from fire. Damage is never negative.

When a unit takes damage, temporary hit points (or anything else the template
lists as a buffer) are used up first, and the rest comes off its hit points.
You can also apply damage directly, without an attack.

Actions also know who the target is. An attack on an undead creature carries
the tag `vs.undead`, so a bonus "against undead" is just a modifier with that
tag.

Some actions make the *target* roll instead: a **save action** names the
target's check (say, a Constitution saving throw) and a DC worked out from the
attacker's stats. A failed save means the action lands; on a success the target
takes half damage or none, as the action says.

### Conditions

A **condition** is a named state from the ruleset, such as poisoned or prone.
While a unit has one, the condition's modifiers apply to the unit's own rolls,
and its *incoming* modifiers apply to attacks against it. A condition can
include others (unconscious includes prone), add tags to the unit, and be
blocked by tags, which is how immunity to a condition works. Actions can add
conditions to their target when they land. Conditions are data, so a ruleset
or overlay can define its own.

### Marking rolls

Some rules don't add a number; they change how you roll, such as advantage.
A **tag modifier** marks a roll with a word (`advantage`), and the ruleset's
hooks decide what that word means. Several sources of the same mark count
once.

## Rulesets

A *ruleset* is a game's rules written as data: which stats and resources units
have, which checks and actions exist, and how they are calculated. It can
include ready-made units, such as a game's monsters, and small pieces of code,
called hooks, for rules that change how rolls work, such as rolling twice and
keeping the higher.

### Building on other rulesets

A ruleset can **extend** another, adding to it or replacing parts of it.
Optional and house rules are **overlays**: small rulesets stacked on top of a
base. When two rulesets define the same thing, the later one wins.

### Choosing a ruleset

Your program can name a ruleset directly. If it doesn't, stonesong-sdk looks, in
order, at:

1. the `STONESONG_SDK_RULESET` environment variable, for example `srd52`;
2. a `stonesong-sdk.json` file in the current folder:

   ```json
   { "ruleset": "srd52", "overlays": ["flanking"] }
   ```

3. otherwise, `core`.

(In JavaScript, which also runs in web pages, your program passes these in
itself.)

### Included rulesets

| Ruleset | What it is                                                         |
|---------|--------------------------------------------------------------------|
| `core`  | Empty on purpose: the default, and a starting point for others     |
| `srd52` | The fifth edition rules from the SRD 5.2.1; see [[Fifth Edition]] |

The rulesets ship inside each language's package, so they work without the
repository's files and in web browsers.
