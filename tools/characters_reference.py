"""Reference implementation of spec/characters.md, used only by gen_vectors.py.

The numbers of the armor, weapons and classes are from the System Reference
Document 5.2.1 (CC-BY-4.0; see LEGAL.md). Only what the vectors use is listed.
"""

from __future__ import annotations

from typing import Any

import srd52_reference as srd

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")

# name: (kind, AC)
ARMOR = {
    "Leather Armor": ("light", 11), "Studded Leather Armor": ("light", 12),
    "Hide Armor": ("medium", 12), "Scale Mail": ("medium", 14),
    "Chain Mail": ("heavy", 16), "Plate Armor": ("heavy", 18),
}
SHIELD = ("Shield", 2)

# name: (category, ranged, damage, two-handed damage, type, properties)
WEAPONS: dict[str, tuple[str, bool, str, str | None, str, set[str]]] = {
    "Blowgun": ("martial", True, "1", None, "piercing", set()),
    "Dagger": ("simple", False, "1d4", None, "piercing", {"finesse", "light", "thrown"}),
    "Dart": ("simple", True, "1d4", None, "piercing", {"finesse", "thrown"}),
    "Greataxe": ("martial", False, "1d12", None, "slashing", set()),
    "Greatsword": ("martial", False, "2d6", None, "slashing", set()),
    "Handaxe": ("simple", False, "1d6", None, "slashing", {"light", "thrown"}),
    "Javelin": ("simple", False, "1d6", None, "piercing", {"thrown"}),
    "Longbow": ("martial", True, "1d8", None, "piercing", set()),
    "Longsword": ("martial", False, "1d8", "1d10", "slashing", set()),
    "Mace": ("simple", False, "1d6", None, "bludgeoning", set()),
    "Quarterstaff": ("simple", False, "1d6", "1d8", "bludgeoning", set()),
    "Rapier": ("martial", False, "1d8", None, "piercing", {"finesse"}),
    "Scimitar": ("martial", False, "1d6", None, "slashing", {"finesse", "light"}),
    "Shortbow": ("simple", True, "1d6", None, "piercing", set()),
    "Shortsword": ("martial", False, "1d6", None, "piercing", {"finesse", "light"}),
    "Spear": ("simple", False, "1d6", "1d8", "piercing", {"thrown"}),
}

# name: (hit die, spellcasting ability, how its levels count for slots)
CLASSES: dict[str, tuple[int, str | None, str | None]] = {
    "Barbarian": (12, None, None), "Bard": (8, "cha", "full"), "Cleric": (8, "wis", "full"),
    "Druid": (8, "wis", "full"), "Fighter": (10, None, None), "Monk": (8, None, None),
    "Paladin": (10, "cha", "half"), "Ranger": (10, "wis", "half"), "Rogue": (8, None, None),
    "Sorcerer": (6, "cha", "full"), "Warlock": (8, "cha", "pact"), "Wizard": (6, "int", "full"),
}

# The Multiclass Spellcaster table: slots of spell level 1, 2, ... by caster level.
SLOTS = {
    1: "2", 2: "3", 3: "42", 4: "43", 5: "432", 6: "433", 7: "4331", 8: "4332", 9: "43331", 10: "43332",
    11: "433321", 12: "433321", 13: "4333211", 14: "4333211", 15: "43332111", 16: "43332111",
    17: "433321111", 18: "433331111", 19: "433332111", 20: "433332211",
}
# The Warlock table: from this level, (slots, their level).
PACT = ((1, 1, 1), (2, 2, 1), (3, 2, 2), (5, 2, 3), (7, 2, 4), (9, 2, 5), (11, 3, 5), (17, 4, 5))
MARTIAL_ARTS = ((1, "1d6"), (5, "1d8"), (11, "1d10"), (17, "1d12"))


def step(table: Any, level: int) -> tuple:
    """The last row of a table that a level has reached."""
    return [row for row in table if row[0] <= level][-1]


def faces(dice: str) -> int:
    """The most that some dice can roll: 12 for 2d6."""
    count, _, sides = dice.partition("d")
    return int(count) * int(sides or 1)


def damage(dice: str, bonus: int) -> str:
    if "d" not in dice:
        return str(max(0, int(dice) + bonus))
    return f"{dice}{bonus:+d}" if bonus else dice


def proficient(weapon: str, proficiencies: list[str]) -> bool:
    category, properties = WEAPONS[weapon][0], WEAPONS[weapon][5]
    for p in proficiencies:
        if p in (category, weapon):
            return True
        if p.startswith("Martial weapons that have the ") and category == "martial":
            if any(q.lower() in properties for q in p.split()):
                return True
    return False


def numbers(character: dict[str, Any]) -> dict[str, Any]:
    """Every number of spec/characters.md for a character."""
    classes = character["classes"]
    levels: dict[str, int] = {}
    for c in classes:
        levels[c["class"]] = c["level"]
    level = sum(levels.values())
    mod = {a: (character["abilities"][a] - 10) // 2 for a in ABILITIES}
    pb = 2 + (level - 1) // 4

    # The overlap with the srd52 ruleset comes from its own reference.
    stats = {f"ability.{a}": {"base": character["abilities"][a]} for a in ABILITIES}
    stats["level"] = {"base": level}
    stats.update({f"proficiency.save.{a}": {"base": 1} for a in character.get("saves", [])})
    stats.update({f"proficiency.skill.{s}": {"base": n} for s, n in character.get("skills", {}).items()})
    unit = srd.unit({"id": "hero", "stats": stats}).variables()
    assert unit["proficiency_bonus"] == pb and all(unit[f"ability.{a}_mod"] == mod[a] for a in ABILITIES)
    skills = {k.removeprefix("skill."): v for k, v in sorted(unit.items()) if k.startswith("skill.")}

    equipped = character.get("equipped", [])
    armor = next((ARMOR[i] for i in equipped if i in ARMOR), None)
    shield = SHIELD[0] in equipped

    dice: dict[int, int] = {}
    for name, n in levels.items():
        dice[CLASSES[name][0]] = dice.get(CLASSES[name][0], 0) + n
    used_dice = character.get("hit_dice_used", {})

    caster = sum(n if CLASSES[c][2] == "full" else (n + 1) // 2 for c, n in levels.items() if CLASSES[c][2] in ("full", "half"))
    used = character.get("spell_slots_used", {})
    slots = {str(i): {"total": int(n), "used": min(int(n), used.get(str(i), 0))} for i, n in enumerate(SLOTS.get(caster, ""), 1)}
    pact = None
    if "Warlock" in levels:
        _, total, slot_level = step(PACT, levels["Warlock"])
        pact = {"level": slot_level, "total": total, "used": min(total, character.get("pact_slots_used", 0))}

    casting = []
    for c in classes:
        ability = CLASSES[c["class"]][1]
        if ability:
            casting.append({"class": c["class"], "ability": ability, "save_dc": 8 + mod[ability] + pb, "attack_bonus": mod[ability] + pb})

    return {
        "level": level,
        "proficiency_bonus": pb,
        "ability_modifiers": mod,
        "saves": {a: unit[f"save.{a}"] for a in ABILITIES},
        "skills": skills,
        "initiative": unit["initiative"] + character.get("initiative_bonus", 0),
        "passive_perception": 10 + skills["perception"],
        "armor_class": armor_class(character, levels, mod, armor, shield),
        "hit_dice": [{"die": d, "total": n, "left": max(0, n - used_dice.get(str(d), 0))} for d, n in sorted(dice.items(), reverse=True)],
        "spell_slots": slots,
        "pact_slots": pact,
        "spellcasting": casting,
        "attacks": attacks(character, levels, mod, pb, armor is not None, shield),
    }


def armor_class(character: dict, levels: dict, mod: dict, armor: tuple[str, int] | None, shield: bool) -> int:
    if armor:
        base = armor[1] + {"light": mod["dex"], "medium": min(2, mod["dex"]), "heavy": 0}[armor[0]]
    else:
        ways = [0]
        if "Barbarian" in levels:
            ways.append(mod["con"])
        if "Monk" in levels and not shield:
            ways.append(mod["wis"])
        if any(c["class"] == "Sorcerer" and c.get("subclass") == "Draconic Sorcery" and c["level"] >= 3 for c in character["classes"]):
            ways.append(mod["cha"])
        base = 10 + mod["dex"] + max(ways)
    if shield and "shield" in character.get("armor_training", []):
        base += SHIELD[1]
    return base + character.get("armor_class_bonus", 0)


def attacks(character: dict, levels: dict, mod: dict, pb: int, armored: bool, shield: bool) -> list[dict[str, Any]]:
    best = max(mod["str"], mod["dex"])
    martial_arts = step(MARTIAL_ARTS, levels["Monk"])[1] if "Monk" in levels and not armored and not shield else None

    def row(name: str, mode: str, to_hit: int, dealt: str, kind: str, two_handed: str | None = None) -> dict[str, Any]:
        return {"name": name, "mode": mode, "attack_bonus": to_hit, "damage": dealt, "damage_type": kind, "two_handed_damage": two_handed}

    out = []
    for name in character.get("equipped", []):
        if name not in WEAPONS:
            continue
        category, ranged, die, two_handed, kind, properties = WEAPONS[name]
        monk = martial_arts is not None and not ranged and (category == "simple" or "light" in properties)
        ability = best if monk or "finesse" in properties else mod["dex" if ranged else "str"]
        if monk and faces(martial_arts) > faces(die):
            die = martial_arts
        if two_handed and (shield or faces(two_handed) <= faces(die)):
            two_handed = None
        to_hit = ability + (pb if proficient(name, character.get("weapon_proficiencies", [])) else 0)
        out.append(row(name, "ranged" if ranged else "melee", to_hit, damage(die, ability), kind, two_handed and damage(two_handed, ability)))
        if "thrown" in properties and not ranged:
            out.append(row(name, "thrown", to_hit, damage(die, ability), kind))
    ability = best if martial_arts else mod["str"]
    out.append(row("Unarmed Strike", "melee", ability + pb, damage(martial_arts or "1", ability), "bludgeoning"))
    return out
