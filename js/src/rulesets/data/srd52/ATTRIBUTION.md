# Attribution: srd52

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.

## Changes

The `srd52` ruleset expresses rules from the SRD 5.2.1 as data and code; it
does not reproduce the SRD's text. Specifically:

- Rules (ability modifiers, Proficiency Bonus, saving throws, skills, Armor
  Class, Initiative, Hit Points, Temporary Hit Points, D20 Tests, Advantage and
  Disadvantage, rolling 20 or 1 on attack rolls, Critical Hits, damage types,
  Resistance, Vulnerability, and Immunity, and the Unarmed Strike) are
  restated as formulas, data, and hooks. See `spec/srd52.md`.
- The Proficiency Bonus is computed by a formula for levels 1 to 20; creatures
  set it directly from their stat blocks.
- The conditions Blinded, Charmed, Deafened, Frightened, Grappled,
  Incapacitated, Invisible, Paralyzed, Petrified, Poisoned, Prone, Restrained,
  Stunned, and Unconscious are restated as data: only their effects on D20
  Tests, attacks against the creature, automatic failures and critical hits,
  resistance, and condition immunity are included. Effects on movement,
  speed, actions and reactions, senses, concentration, and the source of an
  effect are omitted; "within 5 feet" is approximated as a melee attack.
  Exhaustion is not included.
- The ready-made units Giant Rat, Guard, Goblin Warrior, Zombie, Skeleton,
  Giant Centipede, and Ice Mephit are adapted from the SRD 5.2.1's stat blocks.
  Only ability scores, Armor Class, average Hit Points, Proficiency Bonus,
  experience points, saving throw and skill proficiencies, creature size and
  type, damage vulnerabilities and immunities, condition immunities, attack
  and saving throw actions, and the Zombie's Undead Fortitude are included.
  Other traits (such as Pack Tactics and the Ice Mephit's Death Burst), bonus
  actions, recharge, speeds, senses, languages, gear, alignment, attack reach
  and range, areas of effect, and Challenge Rating are omitted. The Guard's
  spear is split into a melee and a thrown action.
