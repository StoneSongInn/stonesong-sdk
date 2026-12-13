"""Hooks of the ``srd52`` ruleset (fifth edition, SRD 5.2.1). See ``spec/srd52.md``.

The ruleset's data (including its conditions) is bundled; :func:`install`
adds its seven hooks, each after its stage's default (order 100 and up). It is registered for ``srd52`` in the default
registry.

    >>> from stonesong_sdk.engine import Modifier, ModifierTarget, Operation
    >>> from stonesong_sdk.rng import Xoshiro128StarStar
    >>> from stonesong_sdk.rulesets import default_registry
    >>> ruleset = default_registry().compose("srd52")
    >>> goblin, guard = ruleset.unit("goblin_warrior", "goblin"), ruleset.unit("guard", "guard")
    >>> advantage = Modifier("adv", ModifierTarget.tagged("attack_roll"), Operation.TAG, "advantage")
    >>> result = goblin.act("scimitar", guard, modifiers=[advantage], rng=Xoshiro128StarStar(4))
    >>> result.check.tags, [part.expression for part in result.damage.parts]
    (('advantage', 'critical_hit'), ['(2d6 + ability.dex_mod)', '2d4'])
"""

from __future__ import annotations

from dataclasses import replace

from stonesong_sdk.dice import Expression
from stonesong_sdk.engine import DamageResolution, Resolution, Stage
from stonesong_sdk.units import IntakeResolution, IntakeStage, Pipelines, ResourceSpend

__all__ = [
    "AUTOMATIC_CRITICAL_ORDER",
    "AUTOMATIC_FAILURE_ORDER",
    "HOOK_ORDER",
    "advantage",
    "automatic_critical",
    "automatic_failure",
    "critical_damage",
    "damage_defenses",
    "install",
    "natural_results",
    "undead_fortitude",
]

#: Order of the srd52 hooks that run first in their stage: after the stage's default.
HOOK_ORDER = 100
#: Order of :func:`automatic_failure`: after :func:`natural_results`.
AUTOMATIC_FAILURE_ORDER = 110
#: Order of :func:`automatic_critical`: after :func:`automatic_failure`.
AUTOMATIC_CRITICAL_ORDER = 120


def advantage(resolution: Resolution) -> None:
    """Check ``modify``: Advantage and Disadvantage.

    Both cancel, however many sources of each; otherwise the first plain
    ``1d20`` of the base expression becomes ``2d20kh1`` or ``2d20kl1``.
    """
    tags = resolution.tags
    if "advantage" in tags and "disadvantage" in tags:
        tags -= {"advantage", "disadvantage"}
        return
    keep = "kh1" if "advantage" in tags else "kl1" if "disadvantage" in tags else None
    if keep is None:
        return
    base = Expression.parse(resolution.base_expression)
    for index, node in enumerate(base.dice_nodes()):
        if node.count == 1 and node.sides == 20 and node.selector is None:
            resolution.base_expression = base.replace_dice(index, f"2d20{keep}").text
            return


def natural_results(resolution: Resolution) -> None:
    """Check ``evaluate``: Rolling 20 or 1, for attack rolls only.

    The kept die of the first d20 term is the natural roll: 20 adds
    ``critical_hit`` and hits; 1 adds ``automatic_miss`` and misses.
    """
    if "attack_roll" not in resolution.request.tags or resolution.roll is None:
        return
    term = next((d for d in resolution.roll.dice if d.sides == 20), None)
    if term is None:
        return
    natural = next(r.value for r in term.rolls if r.kept)
    has_target = resolution.request.target_number is not None
    if natural == 20:
        resolution.tags.add("critical_hit")
        if has_target:
            resolution.success = True
    elif natural == 1:
        resolution.tags.add("automatic_miss")
        if has_target:
            resolution.success = False


def automatic_failure(resolution: Resolution) -> None:
    """Check ``evaluate``: a check tagged ``automatic_failure`` (Paralyzed,
    Petrified, Stunned, and Unconscious Strength and Dexterity saves) fails
    when it has a target number."""
    if "automatic_failure" in resolution.tags and resolution.request.target_number is not None:
        resolution.success = False


def automatic_critical(resolution: Resolution) -> None:
    """Check ``evaluate``: a successful attack roll tagged ``critical_on_hit``
    (melee against a Paralyzed or Unconscious target) is a critical hit."""
    tags = resolution.tags
    if "attack_roll" in resolution.request.tags and "critical_on_hit" in tags and resolution.success is True:
        tags.add("critical_hit")


def critical_damage(resolution: DamageResolution) -> None:
    """Damage ``modify``: Critical Hits roll every damage die twice."""
    if "critical_hit" in resolution.tags:
        for part in resolution.parts:
            part.expression = Expression.parse(part.expression).scale_dice(2).text


def damage_defenses(resolution: IntakeResolution) -> None:
    """Intake ``adjust``: Immunity, then Resistance (halve, rounding down), then
    Vulnerability (double), from the unit's tags (``immunity.fire``,
    ``resistance.all``, ...), read from its effective tags."""
    tags = set(resolution.unit.effective_tags())
    for instance in resolution.instances:
        kind = instance.type
        if f"immunity.{kind}" in tags:
            instance.adjusted = 0
            continue
        if f"resistance.{kind}" in tags or "resistance.all" in tags:
            instance.adjusted //= 2
        if f"vulnerability.{kind}" in tags or "vulnerability.all" in tags:
            instance.adjusted *= 2


def undead_fortitude(resolution: IntakeResolution) -> None:
    """Intake ``apply``: Undead Fortitude, for units with the effective tag
    ``trait.undead_fortitude``.

    When damage drops the unit from above 0 hit points to 0, and it is neither
    radiant (adjusted above 0) nor from a critical hit, the unit makes its
    ``check.save.con`` with target number 5 plus the damage taken. On a success
    it drops to 1 hit point instead, and the intake gains the tag
    ``undead_fortitude``.
    """
    unit = resolution.unit
    if "trait.undead_fortitude" not in unit.effective_tags():
        return
    index = next((i for i, c in enumerate(resolution.changes) if c.resource == "hit_points"), None)
    if index is None:
        return
    change = resolution.changes[index].change
    if not (change.before > 0 and change.after == 0):
        return
    if "critical_hit" in resolution.request_tags:
        return
    if any(i.type == "radiant" and i.adjusted > 0 for i in resolution.instances):
        return
    check = unit.check("check.save.con", target_number=5 + resolution.total, rng=resolution.rng)
    resolution.checks.append(check)
    if check.success:
        after = unit.set_resource("hit_points", 1).after
        resolution.changes[index] = ResourceSpend(
            "hit_points", replace(change, after=after, applied=after - change.before)
        )
        resolution.tags.add("undead_fortitude")


def install(pipelines: Pipelines) -> None:
    """Add the seven srd52 hooks to pipelines."""
    pipelines.check.add_hook(Stage.MODIFY, advantage, HOOK_ORDER)
    pipelines.check.add_hook(Stage.EVALUATE, natural_results, HOOK_ORDER)
    pipelines.check.add_hook(Stage.EVALUATE, automatic_failure, AUTOMATIC_FAILURE_ORDER)
    pipelines.check.add_hook(Stage.EVALUATE, automatic_critical, AUTOMATIC_CRITICAL_ORDER)
    pipelines.damage.add_hook(Stage.MODIFY, critical_damage, HOOK_ORDER)
    pipelines.intake.add_hook(IntakeStage.ADJUST, damage_defenses, HOOK_ORDER)
    pipelines.intake.add_hook(IntakeStage.APPLY, undead_fortitude, HOOK_ORDER)
