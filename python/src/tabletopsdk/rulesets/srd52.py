"""Hooks of the ``srd52`` ruleset (fifth edition, SRD 5.2.1). See ``spec/srd52.md``.

The ruleset's data is bundled; :func:`install` adds its four hooks, each after
its stage's default (order 100). It is registered for ``srd52`` in the default
registry.

    >>> from tabletopsdk.engine import Modifier, ModifierTarget, Operation
    >>> from tabletopsdk.rng import Xoshiro128StarStar
    >>> from tabletopsdk.rulesets import default_registry
    >>> ruleset = default_registry().compose("srd52")
    >>> goblin, guard = ruleset.unit("goblin_warrior", "goblin"), ruleset.unit("guard", "guard")
    >>> advantage = Modifier("adv", ModifierTarget.tagged("attack_roll"), Operation.TAG, "advantage")
    >>> result = goblin.act("scimitar", guard, modifiers=[advantage], rng=Xoshiro128StarStar(4))
    >>> result.check.tags, [part.expression for part in result.damage.parts]
    (('advantage', 'critical_hit'), ['(2d6 + ability.dex_mod)', '2d4'])
"""

from __future__ import annotations

from tabletopsdk.dice import Expression
from tabletopsdk.engine import DamageResolution, Resolution, Stage
from tabletopsdk.units import IntakeResolution, IntakeStage, Pipelines

__all__ = ["HOOK_ORDER", "advantage", "critical_damage", "damage_defenses", "install", "natural_results"]

#: Order of every srd52 hook: after the stage's default.
HOOK_ORDER = 100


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


def critical_damage(resolution: DamageResolution) -> None:
    """Damage ``modify``: Critical Hits roll every damage die twice."""
    if "critical_hit" in resolution.tags:
        for part in resolution.parts:
            part.expression = Expression.parse(part.expression).scale_dice(2).text


def damage_defenses(resolution: IntakeResolution) -> None:
    """Intake ``adjust``: Immunity, then Resistance (halve, rounding down), then
    Vulnerability (double), from the unit's tags (``immunity.fire``,
    ``resistance.all``, ...)."""
    tags = resolution.unit.tags
    for instance in resolution.instances:
        kind = instance.type
        if f"immunity.{kind}" in tags:
            instance.adjusted = 0
            continue
        if f"resistance.{kind}" in tags or "resistance.all" in tags:
            instance.adjusted //= 2
        if f"vulnerability.{kind}" in tags or "vulnerability.all" in tags:
            instance.adjusted *= 2


def install(pipelines: Pipelines) -> None:
    """Add the four srd52 hooks to pipelines."""
    pipelines.check.add_hook(Stage.MODIFY, advantage, HOOK_ORDER)
    pipelines.check.add_hook(Stage.EVALUATE, natural_results, HOOK_ORDER)
    pipelines.damage.add_hook(Stage.MODIFY, critical_damage, HOOK_ORDER)
    pipelines.intake.add_hook(IntakeStage.ADJUST, damage_defenses, HOOK_ORDER)
