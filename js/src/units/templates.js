// @ts-check
/**
 * Unit templates: definitions shared by units. See spec/units.md.
 * @module stonesong-sdk/units/templates
 */
import { Comparator, Modifier, Stat, StatBlock } from "../engine/index.js";
import { byCode, has, hasUnknownKeys, isName, isObject, parse, requireNoDice, tagList } from "../engine/common.js";
import { ErrorCode, SpecError } from "../errors.js";

/** @typedef {import("../dice/expression.js").Expression} Expression */
/** @typedef {import("../engine/checks.js").ComparatorName} ComparatorName */

const TEMPLATE_FIELDS = new Set(["stats", "resources", "checks", "actions", "conditions", "damage"]);
const RESOURCE_FIELDS = new Set(["maximum", "minimum", "initial"]);
const CHECK_FIELDS = new Set(["roll", "tags", "comparator"]);
const ACTION_FIELDS = new Set(["check", "against", "save", "on_success", "damage", "conditions"]);
const SAVE_FIELDS = ["check", "dc"];
const CONDITION_FIELDS = new Set(["modifiers", "incoming", "tags", "includes", "blocked_by"]);

/** How a save action's damage applies when the save succeeds. */
export const OnSuccess = Object.freeze({
  NONE: "none",
  HALF: "half",
});

/** @typedef {typeof OnSuccess[keyof typeof OnSuccess]} OnSuccessName One of the {@link OnSuccess} values. */

/** @type {readonly string[]} */
const ON_SUCCESS = Object.freeze(Object.values(OnSuccess));
const PART_FIELDS = new Set(["type", "roll", "tags", "when"]);
const DAMAGE_FIELDS = new Set(["resource", "buffers"]);

/** @type {readonly string[]} */
const COMPARATORS = Object.freeze(Object.values(Comparator));

/**
 * Parse a dice-free resource bound.
 * @param {unknown} text
 * @param {string} subject
 * @returns {Expression}
 */
export function bound(text, subject) {
  const expression = parse(text, subject, new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, subject));
  requireNoDice(expression, subject);
  return expression;
}

/**
 * Whether tags is an array or Set of names.
 * @param {unknown} tags
 */
export function validTags(tags) {
  const list = tagList(tags);
  return list !== null && list.every(isName);
}

/**
 * Whether value is a damage type: a name without dots.
 * @param {unknown} value
 * @returns {value is string}
 */
export function isDamageType(value) {
  return isName(value) && !value.includes(".");
}

/**
 * A resource every unit of a template has, with bounds that are dice-free
 * formulas over the unit's stats. Immutable.
 */
export class ResourceDefinition {
  /**
   * @param {string} name
   * @param {string} maximum Dice-free expression text.
   * @param {string} [minimum] Dice-free expression text; default `"0"`.
   * @param {string | null} [initial] Dice-free expression text: the starting
   *   amount of a unit whose current amount was never set; default (`null`)
   *   the maximum.
   * @throws {SpecError} `invalid_definition`, a parse error, or
   *   `dice_not_allowed`, with the resource's name as subject.
   */
  constructor(name, maximum, minimum = "0", initial = null) {
    if (!isName(name) || typeof maximum !== "string" || typeof minimum !== "string") {
      throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    }
    if (initial !== null && typeof initial !== "string") {
      throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, name);
    }
    /** @type {string} */
    this.name = name;
    /** @type {Expression} */
    this.maximum = bound(maximum, name);
    /** @type {Expression} */
    this.minimum = bound(minimum, name);
    /** @type {Expression | null} */
    this.initial = initial === null ? null : bound(initial, name);
    Object.freeze(this);
  }

  /** The serialized form (the value of the resource's entry in a template). */
  toJSON() {
    /** @type {Record<string, string>} */
    const out = { maximum: this.maximum.text, minimum: this.minimum.text };
    if (this.initial !== null) {
      out.initial = this.initial.text;
    }
    return out;
  }
}

/**
 * A named check: its roll, tags, and comparator. Immutable.
 *
 * `tags` is stored as a frozen, sorted array of distinct tags.
 */
export class CheckDefinition {
  /**
   * @param {string} name
   * @param {string} roll Expression text; may contain dice.
   * @param {object} [options]
   * @param {Iterable<string>} [options.tags] An array or Set of names.
   * @param {ComparatorName} [options.comparator] A value of {@link Comparator}.
   * @throws {SpecError} `invalid_definition` or the parse error of `roll`,
   *   with the check's name as subject.
   */
  constructor(name, roll, { tags = [], comparator = Comparator.AT_LEAST } = {}) {
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    if (!isName(name) || typeof roll !== "string" || !validTags(tags) || !COMPARATORS.includes(comparator)) {
      throw invalid;
    }
    /** @type {string} */
    this.name = name;
    /** @type {Expression} */
    this.roll = parse(roll, name, invalid);
    /** @type {readonly string[]} */
    this.tags = Object.freeze([...new Set(tags)].sort(byCode));
    /** @type {ComparatorName} */
    this.comparator = comparator;
    Object.freeze(this);
  }

  /**
   * Create a definition from its serialized form, rejecting unknown fields.
   * @param {string} name
   * @param {any} data
   * @param {string | null} [subject] The subject of errors; default name.
   * @returns {CheckDefinition}
   * @throws {SpecError} `invalid_definition` or a parse error, with subject.
   */
  static fromJSON(name, data, subject = null) {
    const errorSubject = subject ?? name;
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, errorSubject);
    if (!isName(name) || !isObject(data) || hasUnknownKeys(data, CHECK_FIELDS)) {
      throw invalid;
    }
    const tags = has(data, "tags") ? data.tags : [];
    const roll = has(data, "roll") ? data.roll : null;
    const comparator = has(data, "comparator") ? data.comparator : Comparator.AT_LEAST;
    if (!Array.isArray(tags) || !validTags(tags) || typeof roll !== "string" || !COMPARATORS.includes(comparator)) {
      throw invalid;
    }
    try {
      return new CheckDefinition(name, roll, { tags, comparator });
    } catch (error) {
      throw error instanceof SpecError ? error.withSubject(errorSubject) : error;
    }
  }

  /** The serialized form (the value of the check's entry in a template). */
  toJSON() {
    return { roll: this.roll.text, tags: [...this.tags], comparator: this.comparator };
  }
}

/**
 * A damage part an action deals, optionally only when the check result has
 * the tag `when`. Immutable; validated by {@link ActionDefinition.fromJSON}.
 */
export class ActionPart {
  /**
   * @param {string} type A damage type: a name without dots.
   * @param {Expression} roll
   * @param {Iterable<string>} [tags] Stored sorted and distinct.
   * @param {string | null} [when] A tag the check result must have.
   */
  constructor(type, roll, tags = [], when = null) {
    /** @type {string} */
    this.type = type;
    /** @type {Expression} */
    this.roll = roll;
    /** @type {readonly string[]} */
    this.tags = Object.freeze([...new Set(tags)].sort(byCode));
    /** @type {string | null} */
    this.when = when;
    Object.freeze(this);
  }

  /** The normalized form defined in spec/units.md. */
  toJSON() {
    /** @type {Record<string, any>} */
    const out = { type: this.type, roll: this.roll.text, tags: [...this.tags] };
    if (this.when !== null) {
      out.when = this.when;
    }
    return out;
  }
}

/**
 * The roll a save action's target makes: its check named `check`, against a
 * target number from `dc`, a dice-free expression over the actor's stats.
 * Immutable; validated by {@link ActionDefinition.fromJSON}.
 */
export class ActionSave {
  /**
   * @param {string} check The name of the target's check definition.
   * @param {Expression} dc Dice-free.
   */
  constructor(check, dc) {
    /** @type {string} */
    this.check = check;
    /** @type {Expression} */
    this.dc = dc;
    Object.freeze(this);
  }

  /** The serialized form. */
  toJSON() {
    return { check: this.check, dc: this.dc.text };
  }
}

/**
 * Something a unit does to a target: a check the actor makes (optionally
 * against a stat of the target), or a save the target makes; then damage
 * parts and conditions when it lands. See "Actions" in spec/units.md.
 * Immutable; use {@link ActionDefinition.fromJSON} to validate.
 */
export class ActionDefinition {
  /**
   * @param {string} name
   * @param {CheckDefinition | null} check The actor's roll; `null` for a save action.
   * @param {object} [options]
   * @param {string | null} [options.against] A stat of the target: the check's target number.
   * @param {ActionSave | null} [options.save] The target's roll; exactly one of check and save.
   * @param {OnSuccessName} [options.onSuccess] Save actions only; default `"none"`.
   * @param {Iterable<ActionPart>} [options.damage]
   * @param {Iterable<string>} [options.conditions] Added to the target when the
   *   action lands; stored sorted and distinct.
   * @throws {SpecError} `invalid_definition` (subject: name) unless exactly
   *   one of check and save is given.
   */
  constructor(name, check, { against = null, save = null, onSuccess = OnSuccess.NONE, damage = [], conditions = [] } = {}) {
    if ((check === null) === (save === null) || (save !== null && against !== null) || !ON_SUCCESS.includes(onSuccess)) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    }
    /** @type {string} */
    this.name = name;
    /** @type {CheckDefinition | null} */
    this.check = check;
    /** @type {string | null} */
    this.against = against;
    /** @type {ActionSave | null} */
    this.save = save;
    /** `null` for an action with a check. @type {OnSuccessName | null} */
    this.onSuccess = save === null ? null : onSuccess;
    /** @type {readonly ActionPart[]} */
    this.damage = Object.freeze([...damage]);
    /** @type {readonly string[]} */
    this.conditions = Object.freeze([...new Set(conditions)].sort(byCode));
    Object.freeze(this);
  }

  /**
   * Create a definition from its serialized form.
   * @param {string} name
   * @param {any} data
   * @returns {ActionDefinition}
   * @throws {SpecError} `invalid_definition`, a parse error, or
   *   `dice_not_allowed` (in `dc`), with the action's name as subject.
   */
  static fromJSON(name, data) {
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    if (!isName(name) || !isObject(data) || hasUnknownKeys(data, ACTION_FIELDS)) {
      throw invalid;
    }
    if (has(data, "check") === has(data, "save")) {
      throw invalid;
    }
    const against = has(data, "against") ? data.against : null;
    const save = has(data, "save") ? data.save : null;
    const parts = has(data, "damage") ? data.damage : [];
    const conditions = has(data, "conditions") ? data.conditions : [];
    if (against !== null && (save !== null || !isName(against))) {
      throw invalid;
    }
    if (has(data, "on_success") && (save === null || !ON_SUCCESS.includes(data.on_success))) {
      throw invalid;
    }
    if (
      has(data, "save") &&
      (!isObject(save) ||
        Object.keys(save).length !== 2 ||
        !SAVE_FIELDS.every((key) => has(save, key)) ||
        !isName(save.check) ||
        typeof save.dc !== "string")
    ) {
      throw invalid;
    }
    if (!Array.isArray(parts) || !Array.isArray(conditions) || !validTags(conditions)) {
      throw invalid;
    }
    for (const part of parts) {
      if (!isObject(part) || hasUnknownKeys(part, PART_FIELDS) || !isDamageType(part.type)) {
        throw invalid;
      }
      const tags = has(part, "tags") ? part.tags : [];
      const when = has(part, "when") ? part.when : null;
      if (typeof part.roll !== "string" || !Array.isArray(tags) || !validTags(tags)) {
        throw invalid;
      }
      if (when !== null && !isName(when)) {
        throw invalid;
      }
    }
    const check = save === null ? CheckDefinition.fromJSON(name, data.check) : null;
    const actionSave = save === null ? null : new ActionSave(save.check, bound(save.dc, name));
    const damage = parts.map(
      (part) =>
        new ActionPart(
          part.type,
          parse(part.roll, name, invalid),
          has(part, "tags") ? part.tags : [],
          has(part, "when") ? part.when : null,
        ),
    );
    const onSuccess = has(data, "on_success") ? data.on_success : OnSuccess.NONE;
    return new ActionDefinition(name, check, { against, save: actionSave, onSuccess, damage, conditions });
  }

  /** The normalized form defined in spec/units.md. */
  toJSON() {
    /** @type {Record<string, any>} */
    const out = {};
    if (this.check !== null) {
      out.check = this.check.toJSON();
      if (this.against !== null) {
        out.against = this.against;
      }
    } else if (this.save !== null) {
      out.save = this.save.toJSON();
      out.on_success = this.onSuccess;
    }
    out.damage = this.damage.map((part) => part.toJSON());
    if (this.conditions.length > 0) {
      out.conditions = [...this.conditions];
    }
    return out;
  }
}

/**
 * A named state a unit can be in. See "Conditions" in spec/units.md.
 * Immutable; use {@link ConditionDefinition.fromJSON} to validate.
 */
export class ConditionDefinition {
  /**
   * @param {string} name
   * @param {object} [options]
   * @param {Iterable<Modifier>} [options.modifiers] Apply to the unit while active.
   * @param {Iterable<Modifier>} [options.incoming] Apply to an actor's check in
   *   an action targeting the unit (not to saves).
   * @param {Iterable<string>} [options.tags] Added to the unit's effective tags.
   * @param {Iterable<string>} [options.includes] Other conditions active with this one.
   * @param {Iterable<string>} [options.blockedBy] Tags that prevent adding it.
   * @throws {SpecError} `invalid_definition` (subject: name) for an invalid
   *   name, modifier, or tag list.
   */
  constructor(name, { modifiers = [], incoming = [], tags = [], includes = [], blockedBy = [] } = {}) {
    const mods = [...modifiers];
    const inc = [...incoming];
    if (
      !isName(name) ||
      ![...mods, ...inc].every((m) => m instanceof Modifier) ||
      ![tags, includes, blockedBy].every(validTags)
    ) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    }
    /** @type {string} */
    this.name = name;
    /** @type {readonly Modifier[]} */
    this.modifiers = Object.freeze(mods);
    /** @type {readonly Modifier[]} */
    this.incoming = Object.freeze(inc);
    /** @type {readonly string[]} */
    this.tags = sortedSet(tags);
    /** @type {readonly string[]} */
    this.includes = sortedSet(includes);
    /** @type {readonly string[]} */
    this.blockedBy = sortedSet(blockedBy);
    Object.freeze(this);
  }

  /**
   * Create a definition from its serialized form.
   * @param {string} name
   * @param {any} data
   * @returns {ConditionDefinition}
   * @throws {SpecError} `invalid_definition` (subject: the condition), then
   *   modifier errors (`modifiers`, then `incoming`).
   */
  static fromJSON(name, data) {
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    if (!isName(name) || !isObject(data) || hasUnknownKeys(data, CONDITION_FIELDS)) {
      throw invalid;
    }
    /** @param {string} key */
    const get = (key) => (has(data, key) ? data[key] : []);
    const [modifiers, incoming, tags, includes, blockedBy] = ["modifiers", "incoming", "tags", "includes", "blocked_by"].map(get);
    if (![modifiers, incoming, tags, includes, blockedBy].every(Array.isArray)) {
      throw invalid;
    }
    if (![tags, includes, blockedBy].every(validTags)) {
      throw invalid;
    }
    return new ConditionDefinition(name, {
      modifiers: modifiers.map((/** @type {any} */ m) => Modifier.fromJSON(m)),
      incoming: incoming.map((/** @type {any} */ m) => Modifier.fromJSON(m)),
      tags,
      includes,
      blockedBy,
    });
  }

  /** The normalized form defined in spec/units.md. */
  toJSON() {
    return {
      modifiers: this.modifiers.map((m) => m.toJSON()),
      incoming: this.incoming.map((m) => m.toJSON()),
      tags: [...this.tags],
      includes: [...this.includes],
      blocked_by: [...this.blockedBy],
    };
  }
}

/**
 * A frozen, sorted array of distinct names.
 * @param {Iterable<string>} names
 * @returns {readonly string[]}
 */
function sortedSet(names) {
  return Object.freeze([...new Set(names)].sort(byCode));
}

/**
 * Check every condition's includes: `unknown_condition` for an undefined
 * name, then `circular_dependency` for the first condition (in name order)
 * on a cycle.
 * @param {Map<string, ConditionDefinition>} conditions In name order.
 * @throws {SpecError}
 */
function checkIncludes(conditions) {
  for (const definition of conditions.values()) {
    for (const included of definition.includes) {
      if (!conditions.has(included)) {
        throw new SpecError(ErrorCode.UNKNOWN_CONDITION, null, undefined, included);
      }
    }
  }
  for (const name of conditions.keys()) {
    const seen = new Set();
    const pending = [...(/** @type {ConditionDefinition} */ (conditions.get(name))).includes];
    while (pending.length > 0) {
      const next = /** @type {string} */ (pending.pop());
      if (next === name) {
        throw new SpecError(ErrorCode.CIRCULAR_DEPENDENCY, null, undefined, name);
      }
      if (!seen.has(next)) {
        seen.add(next);
        pending.push(.../** @type {ConditionDefinition} */ (conditions.get(next)).includes);
      }
    }
  }
}

/** Where damage goes: buffer resources first, in order, then `resource`. Immutable. */
export class DamageEntry {
  /**
   * @param {string} resource
   * @param {Iterable<string>} [buffers]
   */
  constructor(resource, buffers = []) {
    /** @type {string} */
    this.resource = resource;
    /** @type {readonly string[]} */
    this.buffers = Object.freeze([...buffers]);
    Object.freeze(this);
  }

  /** The normalized form. */
  toJSON() {
    return { resource: this.resource, buffers: [...this.buffers] };
  }
}

/**
 * Default stats, resource definitions, check definitions, action definitions,
 * condition definitions, and damage entry shared by units.
 *
 * Immutable. Formulas may name stats that only units define; whether every
 * variable exists is checked when a unit is resolved.
 *
 * @example
 * const template = UnitTemplate.fromJSON({
 *   stats: { level: { base: 1 } },
 *   resources: { hit_points: { maximum: "8 + level * 5" } },
 *   checks: { initiative: { roll: "1d20" } },
 * });
 * [...template.resources.keys()]; // ["hit_points"]
 */
export class UnitTemplate {
  /** @type {Map<string, Stat>} */
  #stats;
  /** @type {Map<string, ResourceDefinition>} */
  #resources;
  /** @type {Map<string, CheckDefinition>} */
  #checks;
  /** @type {Map<string, ActionDefinition>} */
  #actions;
  /** @type {Map<string, ConditionDefinition>} */
  #conditions;
  /** @type {DamageEntry | null} */
  #damage;

  /**
   * @param {object} [options]
   * @param {Iterable<Stat>} [options.stats]
   * @param {Iterable<ResourceDefinition>} [options.resources]
   * @param {Iterable<CheckDefinition>} [options.checks]
   * @param {Iterable<ActionDefinition>} [options.actions]
   * @param {Iterable<ConditionDefinition>} [options.conditions]
   * @param {DamageEntry | null} [options.damage] Where damage goes; `null`
   *   if units of this template cannot take damage.
   * @param {boolean} [options.partial] For a ruleset document's entries: the
   *   damage entry's names need only be names, and conditions may include
   *   conditions defined elsewhere (they may be inherited).
   * @throws {SpecError} `invalid_definition` for a duplicate name (subject:
   *   that name) or an invalid damage entry (subject: `damage`);
   *   `unknown_condition` or `circular_dependency` for invalid includes.
   */
  constructor({ stats = [], resources = [], checks = [], actions = [], conditions = [], damage = null, partial = false } = {}) {
    this.#stats = byName(stats);
    this.#resources = byName(resources);
    this.#checks = byName(checks);
    this.#actions = byName(actions);
    this.#conditions = byName(conditions);
    if (!partial) {
      checkIncludes(this.#conditions);
    }
    if (damage !== null) {
      const valid =
        damage instanceof DamageEntry &&
        [damage.resource, ...damage.buffers].every((n) => isName(n) && (partial || this.#resources.has(n)));
      if (!valid) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, "damage");
      }
    }
    this.#damage = damage;
    Object.freeze(this);
  }

  /**
   * Create a template from its serialized form, validating in the order
   * spec/units.md defines.
   * @param {any} data
   * @param {object} [options]
   * @param {boolean} [options.partial] For a ruleset document's entries,
   *   whose damage entry may name inherited resources.
   * @returns {UnitTemplate}
   * @throws {SpecError} As spec/units.md defines for template validation.
   */
  static fromJSON(data, { partial = false } = {}) {
    if (!isObject(data) || hasUnknownKeys(data, TEMPLATE_FIELDS)) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION);
    }
    const [stats, resources, checks, actions, conditions] = ["stats", "resources", "checks", "actions", "conditions"].map(
      (field) => (has(data, field) ? data[field] : {}),
    );
    const damage = has(data, "damage") ? data.damage : null;
    if (![stats, resources, checks, actions, conditions].every(isObject) || (damage !== null && !isObject(damage))) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION);
    }
    const block = StatBlock.fromJSON({ stats });

    const resourceList = [];
    for (const name of Object.keys(resources).sort(byCode)) {
      const spec = resources[name];
      if (!isName(name) || !isObject(spec) || hasUnknownKeys(spec, RESOURCE_FIELDS) || !has(spec, "maximum")) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, name);
      }
      resourceList.push(
        new ResourceDefinition(
          name,
          spec.maximum,
          has(spec, "minimum") ? spec.minimum : "0",
          has(spec, "initial") ? spec.initial : null,
        ),
      );
    }

    const checkList = Object.keys(checks)
      .sort(byCode)
      .map((name) => CheckDefinition.fromJSON(name, checks[name]));
    const actionList = Object.keys(actions)
      .sort(byCode)
      .map((name) => ActionDefinition.fromJSON(name, actions[name]));
    const conditionList = Object.keys(conditions)
      .sort(byCode)
      .map((name) => ConditionDefinition.fromJSON(name, conditions[name]));
    if (!partial) {
      checkIncludes(byName(conditionList));
    }
    let entry = null;
    if (damage !== null) {
      const buffers = has(damage, "buffers") ? damage.buffers : [];
      if (hasUnknownKeys(damage, DAMAGE_FIELDS) || !Array.isArray(buffers) || typeof damage.resource !== "string") {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, "damage");
      }
      entry = new DamageEntry(damage.resource, buffers);
    }
    return new UnitTemplate({
      stats: block.stats.values(),
      resources: resourceList,
      checks: checkList,
      actions: actionList,
      conditions: conditionList,
      damage: entry,
      partial,
    });
  }

  /** The normalized form defined in spec/units.md. */
  toJSON() {
    return {
      stats: toObject(this.#stats),
      resources: toObject(this.#resources),
      checks: toObject(this.#checks),
      actions: toObject(this.#actions),
      conditions: toObject(this.#conditions),
      damage: this.#damage === null ? null : this.#damage.toJSON(),
    };
  }

  /**
   * Default stats, by name, in name order.
   * @returns {Map<string, Stat>}
   */
  get stats() {
    return new Map(this.#stats);
  }

  /**
   * Resource definitions, by name, in name order.
   * @returns {Map<string, ResourceDefinition>}
   */
  get resources() {
    return new Map(this.#resources);
  }

  /**
   * Check definitions, by name, in name order.
   * @returns {Map<string, CheckDefinition>}
   */
  get checks() {
    return new Map(this.#checks);
  }

  /**
   * Action definitions, by name, in name order.
   * @returns {Map<string, ActionDefinition>}
   */
  get actions() {
    return new Map(this.#actions);
  }

  /**
   * Condition definitions, by name, in name order.
   * @returns {Map<string, ConditionDefinition>}
   */
  get conditions() {
    return new Map(this.#conditions);
  }

  /**
   * Where damage goes, or `null` if units of this template cannot take damage.
   * @returns {DamageEntry | null}
   */
  get damage() {
    return this.#damage;
  }
}

/**
 * Index items by name, in name order, rejecting duplicates.
 * @template {{name: string}} T
 * @param {Iterable<T>} items
 * @returns {Map<string, T>}
 */
function byName(items) {
  /** @type {Map<string, T>} */
  const out = new Map();
  for (const item of items) {
    if (out.has(item.name)) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, item.name);
    }
    out.set(item.name, item);
  }
  return new Map([...out.keys()].sort(byCode).map((name) => [name, /** @type {T} */ (out.get(name))]));
}

/**
 * Serialize a map of named items as a plain object, in map order.
 * @param {Map<string, {toJSON(): any}>} map
 * @returns {Record<string, any>}
 */
export function toObject(map) {
  /** @type {Record<string, any>} */
  const out = {};
  for (const [name, item] of map) {
    out[name] = item.toJSON();
  }
  return out;
}
