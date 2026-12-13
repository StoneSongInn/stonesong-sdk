# Ruleset `srd52`: fifth edition (SRD 5.2.1)

Status: v0 (draft). Conformance vectors: `conformance/rulesets/srd52/` (to be
added).

The `srd52` ruleset implements rules from the System Reference Document 5.2.1
(CC-BY-4.0; see `LEGAL.md` and `rulesets/srd52/ATTRIBUTION.md`). It extends
`core`. Its data is `rulesets/srd52/ruleset.json`; its hooks are code in each
implementation, pinned by the conformance vectors. Every rule here cites the
SRD section it implements. Nothing outside the SRD 5.2.1 is included.

This document fixes names and behavior. The SRD's text is the authority on the
game rules themselves.

## Naming conventions

Stats and checks share one modifier namespace, so check names start with
`check.`:

| Kind     | Pattern                                    | Example                     |
|----------|--------------------------------------------|-----------------------------|
| Ability score / modifier | `ability.<abbr>`, `ability.<abbr>_mod` | `ability.dex`, `ability.dex_mod` |
| Saving throw bonus | `save.<abbr>`                    | `save.wis`                  |
| Skill bonus | `skill.<skill>`                         | `skill.sleight_of_hand`     |
| Proficiency flags | `proficiency.save.<abbr>` (0 or 1), `proficiency.skill.<skill>` (0, 1, or 2 for Expertise) | `proficiency.skill.stealth` |
| Checks   | `check.<abbr>`, `check.save.<abbr>`, `check.skill.<skill>`, `check.initiative` | `check.skill.stealth` |
| Tags     | `ability_check`, `saving_throw`, `attack_roll`, `skill`, and the ability's full name (`dexterity`) | |

`<abbr>` is one of `str`, `dex`, `con`, `int`, `wis`, `cha`.

## Template

**Stats** ("Ability Scores and Modifiers", "Proficiency", "Armor Class",
"Initiative"):

| Stat                     | Definition                                              |
|--------------------------|---------------------------------------------------------|
| `ability.<abbr>`         | base 10, tag `ability`                                  |
| `ability.<abbr>_mod`     | `(ability.<abbr> - 10) / 2` (matches the Ability Modifiers table) |
| `level`                  | base 1                                                  |
| `proficiency_bonus`      | `2 + (level - 1) / 4` (the Proficiency Bonus table for levels 1–20); monsters set it directly from their stat block |
| `proficiency.save.<abbr>`, `proficiency.skill.<skill>` | base 0             |
| `save.<abbr>`            | `ability.<abbr>_mod + proficiency_bonus * proficiency.save.<abbr>` |
| `skill.<skill>`          | `ability.<ability>_mod + proficiency_bonus * proficiency.skill.<skill>`, using the skill's ability from the Skills table |
| `armor_class`            | `10 + ability.dex_mod` ("Base AC")                      |
| `initiative`             | `ability.dex_mod`                                       |
| `hit_point_maximum`      | base 1                                                  |

The eighteen skills and their abilities follow the SRD's Skills table:
acrobatics (dex), animal_handling (wis), arcana (int), athletics (str),
deception (cha), history (int), insight (wis), intimidation (cha),
investigation (int), medicine (wis), nature (int), perception (wis),
performance (cha), persuasion (cha), religion (int), sleight_of_hand (dex),
stealth (dex), survival (wis).

**Resources** ("Hit Points", "Temporary Hit Points"): `hit_points` (maximum
`hit_point_maximum`); `temporary_hit_points` (maximum `9007199254740991`,
initial `0`). **Damage**: resource `hit_points`, buffers
`["temporary_hit_points"]` (temporary hit points are lost first). Temporary hit
points don't stack: callers choose which amount to keep and use
`set_resource`.

**Checks** ("D20 Tests"): `check.<abbr>` (`1d20 + ability.<abbr>_mod`, tags
`ability_check`, ability name); `check.save.<abbr>` (`1d20 + save.<abbr>`, tags
`saving_throw`, ability name); `check.skill.<skill>` (`1d20 + skill.<skill>`,
tags `ability_check`, `skill`, ability name); `check.initiative`
(`1d20 + initiative`, tags `ability_check`, `dexterity`, `initiative`). All use
`at_least` ("equals or exceeds the target number").

**Actions**: `unarmed_strike` ("Unarmed Strike" in the Rules Glossary, damage
option): check `1d20 + ability.str_mod + proficiency_bonus` (tags
`attack_roll`, `melee`), against `armor_class`, damage `1 + ability.str_mod`
bludgeoning.

**Damage types** ("Damage Types"): acid, bludgeoning, cold, fire, force,
lightning, necrotic, piercing, poison, psychic, radiant, slashing, thunder.

## Hooks

| # | Pipeline, stage, order | Rule (SRD section) | Behavior |
|---|------------------------|--------------------|----------|
| 1 | check, `modify`, 100 | Advantage/Disadvantage | If the resolution has both tags `advantage` and `disadvantage`, remove both (the roll has neither, however many sources). Otherwise, if it has one, replace the first dice term of the base expression that is exactly `1d20` with `2d20kh1` (advantage) or `2d20kl1` (disadvantage); multiple sources don't stack because tags are a set. |
| 2 | check, `evaluate`, 100 | Rolling 20 or 1 | Only for checks tagged `attack_roll`. Find the first dice term with 20 sides in the roll; its kept die is the natural roll. A natural 20 adds tag `critical_hit` and, if there is a target number, makes the check succeed. A natural 1 adds tag `automatic_miss` and, if there is a target number, makes it fail. Margin is unchanged. |
| 3 | damage, `modify`, 100 | Critical Hits | If the damage request has tag `critical_hit`, apply `scale_dice(2)` to every part's combined expression (all damage dice, including added ones, are rolled twice; modifiers are not doubled). |
| 4 | intake, `adjust`, 100 | Resistance and Vulnerability; Immunity | For each instance of type `t`: if the unit has tag `immunity.t`, the adjusted amount is 0; otherwise, if it has `resistance.t` or `resistance.all`, halve it (round down); then, if it has `vulnerability.t` or `vulnerability.all`, double it. Runs after the default adjustments ("Order of Application"); multiple instances count once because tags are a set. |

A unit's advantage and disadvantage come from `tag` modifiers (value
`advantage` or `disadvantage`), whether the unit's own or passed for one roll.

## Ready-made units

A small set of monsters from the SRD's monster stat blocks, as `units` in the
ruleset document, chosen to exercise the rules above:

| Id | Stat block | Exercises |
|----|------------|-----------|
| `giant_rat` | Giant Rat (CR 1/8) | Saving throw proficiency, a simple attack |
| `guard` | Guard (CR 1/8) | Skills, an attack usable in melee or at range |
| `goblin_warrior` | Goblin Warrior (CR 1/4) | Extra damage only "if the attack roll had Advantage" (`when`) |
| `zombie` | Zombie (CR 1/4) | Damage immunity |
| `skeleton` | Skeleton (CR 1/4) | Damage vulnerability and immunity |

A stat block maps to unit data as follows: ability scores to `ability.*` bases;
AC, HP (the average), and Proficiency Bonus to `armor_class`,
`hit_point_maximum`, and `proficiency_bonus` bases; saving throws and skills
that differ from the template's formulas to `save.*` and `skill.*` bases; XP to
an `xp` stat; creature size, type, and subtypes to tags (`size.small`, `fey`,
`goblinoid`); resistances, vulnerabilities, and immunities to tags as above;
attack actions to `actions`. Traits, bonus actions, reactions, senses,
languages, gear, and condition immunities are not modeled in v0 and are
omitted; `rulesets/srd52/ATTRIBUTION.md` says so, as CC-BY-4.0 requires
indicating changes.

## Conformance vectors (planned)

`conformance/rulesets/srd52/`: the composed template; ability modifiers and
proficiency bonus across their tables; skill and save bonuses with proficiency
and Expertise; checks with advantage, disadvantage, both, and several sources;
attack rolls with natural 20 and natural 1 (seeds chosen to produce them);
critical damage; damage against resistance, vulnerability, immunity, and
temporary hit points, including the SRD's own worked example (28 fire damage,
an aura reducing damage by 5, resistance to all damage, vulnerability to fire:
22); and each ready-made unit's resolution and attacks.
