# Character sheets: fifth edition (SRD 5.2.1)

Status: v0 (draft). Conformance vectors:
[`conformance/characters/srd52.json`](conformance/characters/srd52.json).

How the choices that make up a player character become the numbers on its
sheet. The libraries here don't implement this yet: they will in milestone M9.
Until then, Tome and scribe test their own code against it
([ADR-0012](../docs/adr/0012-game-rules-live-here.md)).

The SRD's text is the authority on the rules. Sections are named in quotes.

## Character

A character is JSON with these fields. All but `classes` and `abilities` may be
left out, meaning none or 0.

| Field | Value |
|-------|-------|
| `classes` | `[{"class", "subclass", "level"}]`, the starting class first. `subclass` may be left out |
| `abilities` | the final scores: `{"str", "dex", "con", "int", "wis", "cha"}` |
| `saves` | abilities with saving throw proficiency |
| `skills` | skill → 1 (proficient) or 2 (Expertise), named as in [`srd52.md`](srd52.md) |
| `armor_training` | any of `light`, `medium`, `heavy`, `shield` |
| `weapon_proficiencies` | `simple`, `martial`, a weapon's name, or a class's limit in the SRD's words: "Martial weapons that have the Light property" |
| `equipped` | SRD names of what is worn or held, with at most one armor and one Shield. A weapon's row assumes that it is in hand |
| `armor_class_bonus`, `initiative_bonus` | added for anything this document doesn't cover |
| `spell_slots_used` | spell level → used slots |
| `pact_slots_used` | used Pact Magic slots |
| `hit_dice_used` | die size → used Hit Point Dice |

Classes, subclasses and items are named as in the SRD, and their numbers (an
armor's AC, a weapon's damage) are the SRD's. The vectors don't repeat them.

## Numbers

`mod(a)` is the modifier of ability `a`, and PB the Proficiency Bonus for the
sum of the class levels. Division rounds down unless it says otherwise.

| Field | Definition |
|-------|------------|
| `level`, `proficiency_bonus`, `ability_modifiers`, `saves`, `skills` | as in [`srd52.md`](srd52.md#template) |
| `initiative` | `mod(dex)` + `initiative_bonus` |
| `passive_perception` | 10 + the Perception bonus |
| `armor_class` | below |
| `hit_dice` | `[{"die", "total", "left"}]`, largest die first; `left` is at least 0 |
| `spell_slots` | spell level → `{"total", "used"}`, levels with slots only; `used` is at most `total` |
| `pact_slots` | `{"level", "total", "used"}`, or null |
| `spellcasting` | `[{"class", "ability", "save_dc", "attack_bonus"}]` for each class that casts, in the order of `classes`. The DC is 8 + `mod` + PB, and the bonus `mod` + PB |
| `attacks` | below |

**Spell slots** ("Multiclass Spellcaster"): the Multiclass Spellcaster table at
all Bard, Cleric, Druid, Sorcerer and Wizard levels plus half of each of the
Paladin and Ranger levels, rounded up. This equals the class's own table for a
single class. Warlock levels count only for `pact_slots`.

**Armor Class** ("Armor Class", "Armor Training") is a base AC, plus 2 for a
Shield if the character has `shield` training, plus `armor_class_bonus`. Only
one base applies:

- In armor, the armor's: its AC, plus `mod(dex)` for Light armor, or at most 2
  of it for Medium armor. Training with the armor doesn't matter.
- Without armor, the best of 10 + `mod(dex)` and what features give:

| Feature | Base AC |
|---------|---------|
| Barbarian 1, Unarmored Defense | 10 + `mod(dex)` + `mod(con)` |
| Monk 1, Unarmored Defense | 10 + `mod(dex)` + `mod(wis)`; not with a Shield, trained or not |
| Sorcerer 3, Draconic Resilience (Draconic Sorcery) | 10 + `mod(dex)` + `mod(cha)` |

**Attacks** are a list, in the order of `equipped`, with one entry for each weapon, a
second for throwing a Melee weapon with the Thrown property, and at the end
one for Unarmed Strike:

| Field | Value |
|-------|-------|
| `name`, `mode` | the weapon's name, or `Unarmed Strike`; `melee`, `ranged` or `thrown` |
| `attack_bonus` | `mod` of the ability, + PB if proficient. Everyone is proficient with Unarmed Strike |
| `damage` | `1d8+3`, `1d8-1`, or `1d8` if the modifier is 0. Damage without dice is its sum, at least 0 |
| `damage_type` | in lower case |
| `two_handed_damage` | for a Versatile weapon in `melee`, its damage in two hands; null with a Shield equipped, or if it is no better |

- The ability is Strength for Melee weapons and Unarmed Strike, and Dexterity
  for Ranged weapons. With Finesse it is the higher one. Throwing a Melee
  weapon uses the same ability as hitting with it.
- Unarmed Strike deals 1 + `mod(str)` ("Unarmed Strike", "Damage Rolls").
- **Martial Arts** (Monk 1) applies to Unarmed Strike and Monk weapons (Simple
  Melee weapons, and Martial Melee weapons with the Light property) while no
  armor and no Shield is equipped. It uses the higher of Strength and
  Dexterity. Its die replaces the normal damage, or a weapon's die if it is
  larger: 1d6, from Monk level 5 1d8, from 11 1d10, and from 17 1d12.

## Not covered

- What lasts only for a while: spells, conditions, Exhaustion, Rage.
- Feats, Fighting Styles, Weapon Mastery, magic items, and species traits.
- Jack of All Trades. A Bard's `skills` leave it out.
- Unarmored Defense from two classes.
- Speed, Hit Points and prepared spells.

A tool that includes any of these in its numbers has to leave it out when it
runs the vectors.
