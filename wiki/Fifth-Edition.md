# Fifth Edition

The `srd52` ruleset brings the fifth edition rules from the System Reference
Document 5.2.1 (the SRD) to stonesong-sdk. It is the openly licensed part of the
rules, so this project can include it; see [[Legal]]. The precise behavior is in
the [srd52 specification](https://github.com/StoneSongInn/stonesong-sdk/blob/main/spec/srd52.md).

## Using it

Choose `srd52` as your ruleset (see [[Units and Rulesets]]), then build units
from it or use a ready-made monster:

```python
from stonesong_sdk.engine import Modifier, ModifierTarget, Operation
from stonesong_sdk.rulesets import load

ruleset = load({"ruleset": "srd52"})
goblin = ruleset.unit("goblin_warrior", "goblin_1")
guard = ruleset.unit("guard", "guard_1")

advantage = Modifier("flanking", ModifierTarget.tagged("attack_roll"), Operation.TAG, "advantage")
result = goblin.act("scimitar", guard, modifiers=[advantage])
print(result.check.total, result.check.success, result.damage and result.damage.total)
```

## What's included

Every unit gets:

- **Ability scores and modifiers** for Strength, Dexterity, Constitution,
  Intelligence, Wisdom, and Charisma (`ability.dex`, `ability.dex_mod`).
- **Level and Proficiency Bonus**, from +2 at level 1 to +6 at level 17.
- **Saving throws and all eighteen skills**, with proficiency and Expertise
  (`proficiency.skill.stealth` is 0, 1, or 2).
- **Armor Class** (10 + Dexterity modifier unless set), **Initiative**, **Hit
  Points**, and **Temporary Hit Points**.
- **Checks** for every ability, saving throw, and skill, and Initiative.
- **Unarmed Strike**.

## The rules that change rolls

| Rule | How to use it |
|------|---------------|
| **Advantage and Disadvantage** | Add a tag modifier with `advantage` or `disadvantage`. The roll becomes two d20s keeping the higher or lower. Having both cancels them, however many of each. |
| **Rolling 20 or 1** | On attack rolls only: a natural 20 always hits and is a critical hit; a natural 1 always misses. |
| **Critical Hits** | All of the attack's damage dice are rolled twice; bonuses are not doubled. |
| **Resistance, Vulnerability, Immunity** | Give the unit tags such as `resistance.fire`, `vulnerability.bludgeoning`, `immunity.poison`, or `resistance.all`. Immunity takes all of it; resistance halves (rounding down), then vulnerability doubles. |

Damage reduction from features ("reduce the damage by 5") is a modifier on
damage taken and applies before resistance, as the SRD says. Temporary hit
points are lost first.

## Saving throws against a DC

Some actions make the *target* roll instead of the attacker, like the Ice
Mephit's Frost Breath: the target makes a Constitution saving throw against
DC 10. If the save fails, the target takes the full damage; if it succeeds, it
takes half (rounded down) or none, as the action says. The result's `check` is
the target's saving throw.

```python
mephit = ruleset.unit("ice_mephit", "mephit_1")
result = mephit.act("frost_breath", guard)
print(result.check.success, result.intake.total)
```

## Conditions

Every unit can have the SRD's conditions. Add and remove them by name:

```python
guard.add_condition("prone")        # True; False if already prone or immune
goblin.act("scimitar", guard)       # melee attacks against a prone target have advantage
guard.remove_condition("prone")
```

| Condition | What it does here |
|-----------|-------------------|
| Blinded | Its attacks have disadvantage; attacks against it have advantage |
| Charmed, Deafened, Grappled | Can be added and checked for; no effect on rolls yet |
| Frightened | Disadvantage on its ability checks and attacks |
| Incapacitated | Disadvantage on Initiative |
| Invisible | Advantage on its attacks and Initiative; attacks against it have disadvantage |
| Paralyzed | Incapacitated; fails Strength and Dexterity saves; attacks against it have advantage, and a melee hit is a critical hit |
| Petrified | Incapacitated; fails Strength and Dexterity saves; attacks against it have advantage; resistance to all damage; cannot be poisoned |
| Poisoned | Disadvantage on its attacks and ability checks |
| Prone | Its attacks have disadvantage; melee attacks against it have advantage, ranged ones disadvantage |
| Restrained | Disadvantage on its attacks and Dexterity saves; attacks against it have advantage |
| Stunned | Incapacitated; fails Strength and Dexterity saves; attacks against it have advantage |
| Unconscious | Incapacitated and Prone; fails Strength and Dexterity saves; attacks against it have advantage, and a melee hit is a critical hit |

Some actions add a condition when they land, like the Giant Centipede's bite
(Poisoned); the result's `conditions` lists what was added. A unit with the
tag `immunity.condition.poisoned` can't be poisoned. "Within 5 feet" in the
SRD is treated as "a melee attack", since units have no positions yet.
Exhaustion and the effects on movement, actions, and senses are not included.

## Monsters

| Id | Monster | Notable for |
|----|---------|-------------|
| `giant_rat` | Giant Rat | A proficient Dexterity saving throw |
| `guard` | Guard | A spear for melee (`spear`) or throwing (`spear_thrown`) |
| `goblin_warrior` | Goblin Warrior | Extra damage when it attacks with advantage |
| `zombie` | Zombie | Undead Fortitude: a Constitution save to stay at 1 hit point instead of 0 (not against radiant damage or a critical hit) |
| `skeleton` | Skeleton | Vulnerable to bludgeoning, immune to poison |
| `giant_centipede` | Giant Centipede | A bite that poisons |
| `ice_mephit` | Ice Mephit | Frost Breath, a saving throw for half damage; vulnerable to fire |

The monsters carry their ability scores, Armor Class, hit points, proficiency,
saves, skills, defenses, condition immunities, and attacks. Other special
traits (such as Pack Tactics), recharge, movement, senses, and Challenge
Rating are not included yet.

## Not included yet

Spells, exhaustion, positions and areas of effect, character classes, and
equipment.
