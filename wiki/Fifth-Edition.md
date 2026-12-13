# Fifth Edition

The `srd52` ruleset brings the fifth edition rules from the System Reference
Document 5.2.1 (the SRD) to tabletopsdk. It is the openly licensed part of the
rules, so this project can include it; see [[Legal]]. The precise behavior is in
the [srd52 specification](https://github.com/ashahide/tabletopsdk/blob/main/spec/srd52.md).

## Using it

Choose `srd52` as your ruleset (see [[Units and Rulesets]]), then build units
from it or use a ready-made monster:

```python
from tabletopsdk.engine import Modifier, ModifierTarget, Operation
from tabletopsdk.rulesets import load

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

## Monsters

| Id | Monster | Notable for |
|----|---------|-------------|
| `giant_rat` | Giant Rat | A proficient Dexterity saving throw |
| `guard` | Guard | A spear for melee (`spear`) or throwing (`spear_thrown`) |
| `goblin_warrior` | Goblin Warrior | Extra damage when it attacks with advantage |
| `zombie` | Zombie | Immune to poison damage |
| `skeleton` | Skeleton | Vulnerable to bludgeoning, immune to poison |

The monsters carry their ability scores, Armor Class, hit points, proficiency,
saves, skills, defenses, and attacks. Their special traits (such as Pack
Tactics), movement, senses, and Challenge Rating are not included yet.

## Not included yet

Spells, conditions, saving-throw attacks (where the target rolls against a
DC), character classes, and equipment.
