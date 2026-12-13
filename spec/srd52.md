# Ruleset `srd52`: fifth edition (SRD 5.2.1)

Status: v0 (draft). Conformance vectors:
[`conformance/rulesets/srd52/`](conformance/rulesets/srd52/).

**Pending implementation (M7, [ADR-0010](../docs/adr/0010-saves-and-conditions.md), proposed):** conditions, hooks 5 to 7, condition immunities and traits, the Giant Centipede and Ice Mephit, and the vector cases they add. These parts have no vectors or implementations yet.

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
| Conditions | the condition's name in lowercase                 | `poisoned` (effective tag `condition.poisoned`) |
| Defenses (unit tags) | `resistance.<type>`, `vulnerability.<type>`, `immunity.<type>`, `resistance.all`, `vulnerability.all`; condition immunities `immunity.condition.<condition>` | `immunity.condition.poisoned` |
| Traits (unit tags) | `trait.<trait>`                                  | `trait.undead_fortitude` |
| Roll tags added by conditions and hooks | `automatic_failure`, `critical_on_hit`, and those of hooks 2 and 6 | |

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

**Conditions** ("Conditions" in the Rules Glossary). Each condition below is
blocked by `immunity.condition.<name>`. `−` means none. "Auto-fail Str/Dex"
is a `tag` modifier with value `automatic_failure` targeting each of
`check.save.str` and `check.save.dex` (see hook 5); "advantage" and
"disadvantage" are `tag` modifiers with those values, on the given targets.

| Condition | `modifiers` (the unit's own rolls) | `incoming` (attacks against it) | `tags`, `includes` | Not modeled |
|-----------|------------------------------------|---------------------------------|--------------------|-------------|
| `blinded` | disadvantage on `#attack_roll` | advantage on `#attack_roll` | − | Can't see; failing checks that need sight |
| `charmed` | − | − | − | Everything (needs the charmer: can't attack it; it has Advantage on social checks) |
| `deafened` | − | − | − | Can't hear; failing checks that need hearing |
| `frightened` | disadvantage on `#ability_check` and `#attack_roll` | − | − | Assumes the source of fear is in sight; can't approach |
| `grappled` | − | − | − | Speed 0; Disadvantage against other targets (needs the grappler) |
| `incapacitated` | disadvantage on `#initiative` (Surprised) | − | − | Can't take actions, Bonus Actions, or Reactions (callers enforce); Concentration; speech |
| `invisible` | advantage on `#attack_roll` and `#initiative` | disadvantage on `#attack_roll` | − | Concealed; creatures that can see it |
| `paralyzed` | auto-fail Str/Dex | advantage on `#attack_roll`; `critical_on_hit` on `#melee` | includes `incapacitated` | Speed 0 |
| `petrified` | auto-fail Str/Dex | advantage on `#attack_roll` | tags `resistance.all`, `immunity.condition.poisoned`; includes `incapacitated` | Becoming an object; weight; aging; Speed 0 |
| `poisoned` | disadvantage on `#attack_roll` and `#ability_check` | − | − | − |
| `prone` | disadvantage on `#attack_roll` | advantage on `#melee`; disadvantage on `#ranged` | − | Movement; standing up |
| `restrained` | disadvantage on `#attack_roll` and on `check.save.dex` | advantage on `#attack_roll` | − | Speed 0 |
| `stunned` | auto-fail Str/Dex | advantage on `#attack_roll` | includes `incapacitated` | − |
| `unconscious` | auto-fail Str/Dex | advantage on `#attack_roll`; `critical_on_hit` on `#melee` | includes `incapacitated`, `prone` | Dropping what it holds; unaware |

Modifier ids are `<condition>.<effect>` (for example `poisoned.attack_roll`).
Exhaustion, which has levels, is not included in v0. Durations are not modeled:
callers remove conditions when they end.

**Approximation.** The SRD's "within 5 feet" (Prone, and automatic critical
hits against Paralyzed and Unconscious creatures) is approximated as "a melee
attack" (`#melee`), and "beyond 5 feet" as a ranged attack (`#ranged`): there
are no positions yet. A reach weapon used from 10 feet therefore counts as
within 5 feet.

**Damage types** ("Damage Types"): acid, bludgeoning, cold, fire, force,
lightning, necrotic, piercing, poison, psychic, radiant, slashing, thunder.

## Hooks

| # | Pipeline, stage, order | Rule (SRD section) | Behavior |
|---|------------------------|--------------------|----------|
| 1 | check, `modify`, 100 | Advantage/Disadvantage | If the resolution has both tags `advantage` and `disadvantage`, remove both (the roll has neither, however many sources). Otherwise, if it has one, replace the first dice term of the base expression that is exactly `1d20` (one die, 20 sides, no selector) with `2d20kh1` (advantage) or `2d20kl1` (disadvantage); multiple sources don't stack because tags are a set. |
| 2 | check, `evaluate`, 100 | Rolling 20 or 1 | Only for checks tagged `attack_roll`. Find the first dice term with 20 sides in the roll; its first kept die is the natural roll (if there is no such term or kept die, nothing happens). A natural 20 adds tag `critical_hit` and, if there is a target number, makes the check succeed. A natural 1 adds tag `automatic_miss` and, if there is a target number, makes it fail. Margin is unchanged. |
| 3 | damage, `modify`, 100 | Critical Hits | If the damage resolution's tags (initially the request's) include `critical_hit`, apply `scale_dice(2)` to every part's combined expression (all damage dice, including added ones, are rolled twice; modifiers are not doubled). |
| 4 | intake, `adjust`, 100 | Resistance and Vulnerability; Immunity | For each instance of type `t`: if the unit has tag `immunity.t`, the adjusted amount is 0; otherwise, if it has `resistance.t` or `resistance.all`, halve it (round down); then, if it has `vulnerability.t` or `vulnerability.all`, double it. Runs after the default adjustments ("Order of Application"); multiple instances count once because tags are a set. |
| 5 | check, `evaluate`, 110 | Saving Throws Affected (Paralyzed, Petrified, Stunned, Unconscious) | If the resolution has tag `automatic_failure` and a target number, the check fails (after hook 2). |
| 6 | check, `evaluate`, 120 | Automatic Critical Hits (Paralyzed, Unconscious) | For checks tagged `attack_roll` that succeed and have tag `critical_on_hit`, add tag `critical_hit` (so hook 3 doubles the damage dice). |
| 7 | intake, `apply`, 100 | Undead Fortitude (Zombie) | If the unit has tag `trait.undead_fortitude`; its `hit_points` went from above 0 to 0 in this intake; no instance of type `radiant` has an adjusted amount above 0; and the intake's request tags do not include `critical_hit`: the unit makes its check `check.save.con` (through its check pipeline, with the intake's random source) against target number 5 plus the intake's `total`. The check result is appended to `checks`. On a success, `hit_points` is set to 1 (updating its `changes` entry) and tag `undead_fortitude` is added. |

Hooks read a unit's effective tags (see [units](units.md#conditions)), so hook 4
sees `resistance.all` from Petrified.

A unit's advantage and disadvantage come from `tag` modifiers (value
`advantage` or `disadvantage`): the unit's own, its conditions' `modifiers`,
the target's conditions' `incoming`, or passed for one roll. Hook 1 sees them
all together, so advantage from a Prone target and disadvantage from the
attacker's own Poisoned condition cancel.

Traits that depend on positions, such as Pack Tactics ("Advantage on an attack
roll against a creature if at least one of [its] allies is within 5 feet"), are
left to callers, who pass an `advantage` tag modifier when the trait applies.

## Ready-made units

A small set of monsters from the SRD's monster stat blocks, as `units` in the
ruleset document, chosen to exercise the rules above:

| Id | Stat block | Exercises |
|----|------------|-----------|
| `giant_rat` | Giant Rat (CR 1/8) | Saving throw proficiency, a simple attack |
| `guard` | Guard (CR 1/8) | Skills, an attack usable in melee (`spear`) or thrown (`spear_thrown`) |
| `goblin_warrior` | Goblin Warrior (CR 1/4) | Extra damage only "if the attack roll had Advantage" (`when`) |
| `zombie` | Zombie (CR 1/4) | Damage immunity |
| `skeleton` | Skeleton (CR 1/4) | Damage vulnerability and immunity |
| `giant_centipede` | Giant Centipede (CR 1/4) | An attack that adds a condition (`bite`: Poisoned) |
| `ice_mephit` | Ice Mephit (CR 1/2) | A save action with half damage on a success (`frost_breath`: Constitution DC 10, 3d4 Cold); damage of two types (`claw`); condition immunities |

The Zombie also gains tags `trait.undead_fortitude` and the condition
immunities of its stat block; the Skeleton gains its condition immunities.
Condition immunities are listed for every creature as
`immunity.condition.<name>` (Exhaustion included, though not yet modeled).

A stat block maps to unit data as follows: ability scores to `ability.*` bases;
AC, HP (the average), and Proficiency Bonus to `armor_class`,
`hit_point_maximum`, and `proficiency_bonus` bases; saving throw and skill
proficiencies to `proficiency.*` flags (2 for Expertise), so the template's
formulas produce the printed bonuses; XP to an `xp` stat; creature size, type,
and subtypes to tags (`size.small`, `fey`, `goblinoid`); damage resistances,
vulnerabilities, and immunities, and condition immunities, to tags as above;
save DCs to `save.dc` formulas over the unit's stats (`8 + <ability>_mod +
proficiency_bonus`, which equals the printed DC for every included creature); attack actions to `actions`,
whose rolls are formulas over the unit's stats (for example
`1d20 + ability.dex_mod + proficiency_bonus`) that equal the printed attack
and damage bonuses. Initiative equals the Dexterity modifier for every included
creature. Traits, bonus actions, reactions, senses,
languages, and gear are not modeled in v0 and are
omitted, and of traits only Undead Fortitude is modeled; `rulesets/srd52/ATTRIBUTION.md` says so, as CC-BY-4.0 requires
indicating changes.

## Hook installers

Each implementation installs the seven hooks with the `srd52` installer
registered for the bundled ruleset (see [rulesets](rulesets.md#bundled-rulesets)).
Hooks run after the stage's default, at the orders listed above.

## Conformance vectors

In `conformance/rulesets/srd52/`, all composed from the default registry:

| File | Cases |
|------|-------|
| `template.json` | `unit` data → `variables`, the values of the listed stats (ability modifiers, proficiency bonus by level, saves, skills, Expertise, AC, initiative); the composed `template` for reference |
| `units.json` | ready-made unit (case `name`) → listed stat values from its stat block, and its action names |
| `checks.json` | `unit`, `check`, `seed` → check result (advantage, disadvantage, cancelling, natural 20 and 1 outside attacks, conditions on the roller: Poisoned, Frightened, Restrained saves, automatic failure, Invisible and Incapacitated initiative) |
| `conditions.json` | ready-made or composed unit + operations → results (every condition's effective tags, modifiers, and blocking; Petrified blocking Poisoned; includes) |
| `actions.json` | `actor`, `target` (`{"ready_made": name}` or unit data), `act`, `seed` → action result and `target_resources` (hits, misses, natural 20 and 1, conditional damage, critical damage, defenses, `vs.undead`; save actions with full and half damage and immunity; Poisoned added and blocked; incoming advantage and disadvantage from Prone, Blinded, Invisible, and Restrained targets; automatic critical hits against Paralyzed and Unconscious targets in melee but not at range; Undead Fortitude) |
| `damage.json` | `target`, `instances`, optional `tags` and `seed` → intake result, `hit_points`, `temporary_hit_points` (immunity, resistance, vulnerability, temporary hit points, and the SRD's worked example: 28 fire damage, an aura reducing damage by 5, resistance to all damage, vulnerability to fire: 22; Petrified resistance; Undead Fortitude succeeding, failing, and skipped for radiant damage and critical hits) |
