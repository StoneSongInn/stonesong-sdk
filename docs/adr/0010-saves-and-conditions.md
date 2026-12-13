# ADR-0010: Saving-throw actions, conditions, and rolls during damage intake

- **Status:** Proposed
- **Date:** 2026-12-13

## Context

Milestone M7 adds three fifth edition mechanics:
- effects that call for a saving throw (the target rolls against the actor's
  DC, often taking half damage on a success);
- conditions such as Poisoned and Prone;
- monster traits.

The lower layers cannot express any of them yet:
- an action's roll is always made by the actor;
- a unit's tags and modifiers change only by hand;
- the intake pipeline cannot roll dice.

Per ADR-0001, ADR-0006, and ADR-0008, the mechanisms must be generic and the
game rules data or ruleset hooks.

## Decision

1. **Save actions.** An action has either `check` (rolled by the actor, as
   now) or `save`.
   - `save` is `{"check": <the target's check name>, "dc": <formula>}`. The
     target makes that check through its own pipeline, with the DC evaluated
     from the actor's stats as the target number.
   - Damage is rolled by the actor and dealt in full if the save fails.
   - On a success it is dealt only if `on_success` is `"half"`: each part is
     halved, rounding down. The default is `"none"`.
   - The call's modifiers apply to the action's roll, whoever makes it.
2. **Conditions are template data.**
   - A template defines `conditions` by name. Each definition has:
     - `modifiers`: they apply to the unit's own stats, checks, and damage
       taken;
     - `incoming`: they apply to an actor's check in an action that targets
       the unit;
     - `tags`: unit tags while the condition is active;
     - `includes`: other conditions it brings along;
     - `blocked_by`: unit tags that prevent it.
   - A unit has `conditions` (names) and the operations `add_condition` and
     `remove_condition`.
   - Its effective tags are its own tags, plus `condition.<name>` and the
     `tags` of every active condition (including those reached through
     `includes`).
   - Its effective modifiers are its own, then its conditions'.
   - Conditions have no duration: there are no turns or clocks yet, so
     callers remove them.
3. **Actions can apply conditions.** An action's `conditions` are added to the
   target when the action lands: an attack that does not fail, or a save that
   fails. Each one is added unless blocked. The action result lists the
   conditions added.
4. **Intake can roll.** `take_damage` takes optional `tags` (an action passes
   the damage result's tags, such as `critical_hit`) and a random source. The
   intake result gains `checks`, the check results made by hooks. This lets a
   ruleset implement traits such as Undead Fortitude as hooks.
5. **srd52 expresses conditions as data and three new hooks.**
   - Fourteen of the SRD's fifteen conditions become condition definitions,
     whose effects are tag modifiers (advantage, disadvantage) and tags
     (`resistance.all`). Exhaustion, which has levels, is deferred.
   - New hooks:
     - automatic failure of saving throws (Paralyzed, Stunned, and so on);
     - automatic critical hits against Paralyzed and Unconscious targets;
     - the Undead Fortitude trait.
   - Monsters gain condition immunities as tags
     (`immunity.condition.poisoned`, used in `blocked_by`), and the ruleset
     adds the Giant Centipede (a hit that poisons) and the Ice Mephit (a breath
     weapon with a save for half damage).
6. **Distance is approximated by attack type.** The SRD's "within 5 feet" (for
   Prone and automatic critical hits) is approximated as "a melee attack". The
   approximation is listed in `spec/srd52.md` and `ATTRIBUTION.md`. Traits
   that depend on positions, such as Pack Tactics, are left to callers, who
   pass an `advantage` tag modifier.
7. **Implementation in one pull request** after this design is accepted:
   generic additions with vectors, then srd52 data, hooks, and vectors, in all
   three languages.

## Consequences

- The lower layers still know no game. "Half" is a generic damage option, and
  conditions are named bundles of modifiers and tags.
- Breaking changes before 1.0:
  - action results gain `conditions`, and intake results gain `checks`, so
    existing vectors are regenerated;
  - a unit's effective tags and modifiers now include its conditions'.
- New error code: `unknown_condition`.
- Durations, turns, recharge abilities, death triggers (such as a mephit's
  Death Burst), and Exhaustion wait for a later milestone on encounters and
  time.
