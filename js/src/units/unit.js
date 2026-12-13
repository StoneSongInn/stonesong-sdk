// @ts-check
/**
 * Units: game entities with stats, resources, modifiers, checks, actions,
 * and damage. See spec/units.md.
 * @module stonesong-sdk/units/unit
 */
import { Expression } from "../dice/expression.js";
import { CheckRequest, DamagePart, DamageRequest, Modifier, Resource, StatBlock } from "../engine/index.js";
import {
  byCode,
  evaluateDiceFree,
  has,
  hasUnknownKeys,
  isName,
  isObject,
  isSafeInt,
  noNegativeZero,
} from "../engine/common.js";
import { ErrorCode, SpecError } from "../errors.js";
import { MAX_SAFE_INTEGER, SystemRandom } from "../rng/source.js";
import { DamageInstance, Pipelines } from "./intake.js";
import { ActionDefinition, OnSuccess, UnitTemplate, bound, toObject, validTags } from "./templates.js";

/** @typedef {import("../engine/checks.js").CheckResult} CheckResult */
/** @typedef {import("../engine/damage.js").DamageResult} DamageResult */
/** @typedef {import("./intake.js").IntakeResult} IntakeResult */
/** @typedef {import("../engine/modifiers.js").ModifierOutcome} ModifierOutcome */
/** @typedef {import("../engine/resources.js").ResourceChange} ResourceChange */
/** @typedef {import("../engine/stats.js").Stat} Stat */
/** @typedef {import("../rng/source.js").RandomSource} RandomSource */

const UNIT_FIELDS = new Set(["id", "name", "tags", "stats", "resources", "actions", "modifiers", "conditions"]);
const ENTRY_FIELDS = new Set(["current", "maximum", "minimum"]);

/**
 * A unit's own data for one resource: its amount and any bounds that replace
 * the template's. Immutable.
 */
export class ResourceEntry {
  /**
   * @param {string} name
   * @param {object} [options]
   * @param {number | null} [options.current] A safe integer, or null if not set.
   * @param {string | null} [options.maximum] Dice-free expression text, or null.
   * @param {string | null} [options.minimum] Dice-free expression text, or null.
   * @throws {SpecError} `invalid_definition`, a parse error, or
   *   `dice_not_allowed`, with the resource's name as subject.
   */
  constructor(name, { current = null, maximum = null, minimum = null } = {}) {
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof name === "string" ? name : null);
    if (!isName(name) || (current !== null && !isSafeInt(current))) {
      throw invalid;
    }
    if (![maximum, minimum].every((text) => text === null || typeof text === "string")) {
      throw invalid;
    }
    /** @type {string} */
    this.name = name;
    /** @type {number | null} */
    this.current = current === null ? null : noNegativeZero(current);
    /** @type {Expression | null} */
    this.maximum = maximum === null ? null : bound(maximum, name);
    /** @type {Expression | null} */
    this.minimum = minimum === null ? null : bound(minimum, name);
    Object.freeze(this);
  }
}

/** A resource's resolved amount and bounds. Immutable. */
export class ResourceState {
  /**
   * @param {number} current
   * @param {number} minimum
   * @param {number} maximum
   */
  constructor(current, minimum, maximum) {
    this.current = current;
    this.minimum = minimum;
    this.maximum = maximum;
    Object.freeze(this);
  }

  /** The serialized form. */
  toJSON() {
    return { current: this.current, minimum: this.minimum, maximum: this.maximum };
  }
}

/** A unit's resolved stats and resources, each in name order. Immutable. */
export class UnitResolution {
  /**
   * @param {Map<string, ModifierOutcome>} stats
   * @param {Map<string, ResourceState>} resources
   */
  constructor(stats, resources) {
    /** @type {Map<string, ModifierOutcome>} */
    this.stats = new Map(stats);
    /** @type {Map<string, ResourceState>} */
    this.resources = new Map(resources);
    Object.freeze(this);
  }

  /** The serialized form defined in spec/units.md. */
  toJSON() {
    return { stats: toObject(this.stats), resources: toObject(this.resources) };
  }
}

/**
 * The outcome of an action: its check (the actor's check or the target's
 * save), the damage dealt and taken (both `null` when no damage was dealt),
 * and the conditions added to the target. Immutable.
 */
export class ActionResult {
  /**
   * @param {CheckResult} check
   * @param {DamageResult | null} damage
   * @param {IntakeResult | null} intake
   * @param {Iterable<string>} [conditions] Conditions added, in name order.
   */
  constructor(check, damage, intake, conditions = []) {
    this.check = check;
    this.damage = damage;
    this.intake = intake;
    /** @type {readonly string[]} */
    this.conditions = Object.freeze([...conditions]);
    Object.freeze(this);
  }

  /** The serialized form defined in spec/units.md. */
  toJSON() {
    return {
      check: this.check.toJSON(),
      damage: this.damage === null ? null : this.damage.toJSON(),
      intake: this.intake === null ? null : this.intake.toJSON(),
      conditions: [...this.conditions],
    };
  }
}

/**
 * A game entity made from a template and its own data. Mutable.
 *
 * Every operation resolves the unit first, so it sees current stats and
 * resource bounds.
 *
 * @example
 * const template = UnitTemplate.fromJSON({
 *   stats: { level: { base: 2 } },
 *   resources: { hit_points: { maximum: "8 + level * 5" } },
 * });
 * const scout = Unit.fromJSON({ id: "scout" }, template);
 * scout.changeResource("hit_points", -5).after; // 13
 */
export class Unit {
  /** @type {string} */
  #id;
  /** @type {string} */
  #name;
  /** @type {readonly string[]} */
  #tags;
  /** @type {UnitTemplate} */
  #template;
  /** @type {StatBlock} */
  #block;
  /** @type {Map<string, Stat>} */
  #stats;
  /** @type {Map<string, ResourceEntry>} */
  #entries;
  /** @type {Map<string, ActionDefinition>} */
  #actions;
  /** @type {Modifier[]} */
  #modifiers;
  /** @type {string[]} */
  #conditions;
  /** @type {Pipelines} */
  #pipelines;
  /** @type {Map<string, number | null>} */
  #current;

  /**
   * @param {string} id Identifies the unit.
   * @param {object} [options]
   * @param {UnitTemplate} [options.template] Shared definitions; default an empty template.
   * @param {string} [options.name] Display name.
   * @param {Iterable<string>} [options.tags] Descriptive labels; they do not affect modifier matching.
   * @param {Iterable<Stat>} [options.stats] Stats added to, or replacing by name, the template's.
   * @param {Iterable<ResourceEntry>} [options.resources] The unit's resource entries.
   * @param {Iterable<ActionDefinition>} [options.actions] Actions added to, or replacing by name, the template's.
   * @param {Iterable<Modifier>} [options.modifiers] Apply to the unit's stats, checks, actions, and damage.
   * @param {Iterable<string>} [options.conditions] Active conditions, each defined by
   *   the template; duplicates are dropped, keeping the first.
   * @param {Pipelines} [options.pipelines] Resolve the unit's checks, damage, and damage taken;
   *   default a new {@link Pipelines}.
   * @throws {SpecError} As spec/units.md defines for unit validation.
   */
  constructor(
    id,
    {
      template,
      name = "",
      tags = [],
      stats = [],
      resources = [],
      actions = [],
      modifiers = [],
      conditions = [],
      pipelines,
    } = {},
  ) {
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof id === "string" ? id : null);
    if (!isName(id) || typeof name !== "string" || !validTags(tags) || !validTags(conditions)) {
      throw invalid;
    }
    this.#template = template ?? new UnitTemplate();
    const own = new StatBlock(stats).stats;
    this.#block = new StatBlock(new Map([...this.#template.stats, ...own]).values());
    const definitions = this.#template.resources;
    /** @type {Map<string, ResourceEntry>} */
    const entries = new Map();
    for (const entry of [...resources].sort((a, b) => byCode(a.name, b.name))) {
      if (entries.has(entry.name) || (!definitions.has(entry.name) && entry.maximum === null)) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, entry.name);
      }
      entries.set(entry.name, entry);
    }
    this.#id = id;
    this.#name = name;
    this.#tags = Object.freeze([...new Set(tags)].sort(byCode));
    this.#stats = own;
    this.#entries = entries;
    const ownActions = [...actions].sort((a, b) => byCode(a.name, b.name));
    this.#actions = new Map(ownActions.map((action) => [action.name, action]));
    this.#modifiers = [...modifiers];
    const definedConditions = this.#template.conditions;
    for (const condition of conditions) {
      if (!definedConditions.has(condition)) {
        throw new SpecError(ErrorCode.UNKNOWN_CONDITION, null, undefined, condition);
      }
    }
    this.#conditions = [...new Set(conditions)];
    this.#pipelines = pipelines ?? new Pipelines();
    const names = [...new Set([...definitions.keys(), ...entries.keys()])].sort(byCode);
    this.#current = new Map(names.map((n) => [n, entries.get(n)?.current ?? null]));
  }

  /**
   * Create a unit from its serialized form, validating in the order
   * spec/units.md defines.
   * @param {any} data
   * @param {UnitTemplate | null} [template] Default an empty template.
   * @param {Pipelines | null} [pipelines] Default a new {@link Pipelines}.
   * @returns {Unit}
   * @throws {SpecError} As spec/units.md defines for unit validation.
   */
  static fromJSON(data, template = null, pipelines = null) {
    const shared = template ?? new UnitTemplate();
    const rawId = isObject(data) ? data.id : null;
    const invalid = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, typeof rawId === "string" ? rawId : null);
    if (!isObject(data) || hasUnknownKeys(data, UNIT_FIELDS) || !isName(rawId)) {
      throw invalid;
    }
    /** @param {string} key @param {any} fallback */
    const get = (key, fallback) => (has(data, key) ? data[key] : fallback);
    const name = get("name", "");
    const tags = get("tags", []);
    const stats = get("stats", {});
    const resources = get("resources", {});
    const modifiers = get("modifiers", []);
    const actions = get("actions", {});
    const conditions = get("conditions", []);
    if (typeof name !== "string" || !Array.isArray(tags) || !validTags(tags) || !isObject(stats)) {
      throw invalid;
    }
    if (!Array.isArray(conditions) || !validTags(conditions)) {
      throw invalid;
    }
    if (!isObject(resources) || !isObject(actions) || !Array.isArray(modifiers)) {
      throw invalid;
    }
    const own = StatBlock.fromJSON({ stats }).stats.values();
    const definitions = shared.resources;
    const entries = [];
    for (const res of Object.keys(resources).sort(byCode)) {
      const spec = resources[res];
      const invalidEntry = new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, res);
      if (!isName(res) || !isObject(spec) || hasUnknownKeys(spec, ENTRY_FIELDS)) {
        throw invalidEntry;
      }
      if (has(spec, "current") && !isSafeInt(spec.current)) {
        throw invalidEntry;
      }
      if (!definitions.has(res) && !has(spec, "maximum")) {
        throw invalidEntry;
      }
      entries.push(
        new ResourceEntry(res, {
          current: has(spec, "current") ? spec.current : null,
          maximum: has(spec, "maximum") ? spec.maximum : null,
          minimum: has(spec, "minimum") ? spec.minimum : null,
        }),
      );
    }
    const ownActions = Object.keys(actions)
      .sort(byCode)
      .map((action) => ActionDefinition.fromJSON(action, actions[action]));
    const parsedModifiers = modifiers.map((m) => Modifier.fromJSON(m));
    return new Unit(rawId, {
      template: shared,
      name,
      tags,
      stats: own,
      resources: entries,
      actions: ownActions,
      modifiers: parsedModifiers,
      conditions,
      pipelines: pipelines ?? undefined,
    });
  }

  // -- Properties -----------------------------------------------------------

  /** Identifies the unit. */
  get id() {
    return this.#id;
  }

  /** Display name. */
  get name() {
    return this.#name;
  }

  /**
   * Descriptive labels, sorted and distinct.
   * @returns {readonly string[]}
   */
  get tags() {
    return this.#tags;
  }

  /** Shared definitions. */
  get template() {
    return this.#template;
  }

  /**
   * The pipelines that resolve this unit's checks, damage, and damage taken;
   * hooks may be added.
   * @returns {Pipelines}
   */
  get pipelines() {
    return this.#pipelines;
  }

  /**
   * The unit's actions, the template's and its own, by name, in name order.
   * @returns {Map<string, ActionDefinition>}
   */
  get actions() {
    const merged = new Map([...this.#template.actions, ...this.#actions]);
    return new Map([...merged.keys()].sort(byCode).map((name) => [name, /** @type {ActionDefinition} */ (merged.get(name))]));
  }

  /**
   * The unit's modifiers, in order (a frozen copy).
   * @returns {readonly Modifier[]}
   */
  get modifiers() {
    return Object.freeze([...this.#modifiers]);
  }

  /**
   * The unit's own conditions, in the order given and added (a frozen copy).
   * @returns {readonly string[]}
   */
  get conditions() {
    return Object.freeze([...this.#conditions]);
  }

  // -- Conditions -----------------------------------------------------------

  /**
   * The conditions in effect: the unit's own and, transitively, those they
   * include, each once, in name order.
   * @returns {string[]}
   */
  activeConditions() {
    const definitions = this.#template.conditions;
    /** @type {Set<string>} */
    const active = new Set();
    const pending = [...this.#conditions];
    while (pending.length > 0) {
      const name = /** @type {string} */ (pending.pop());
      if (!active.has(name)) {
        active.add(name);
        pending.push(...(definitions.get(name)?.includes ?? []));
      }
    }
    return [...active].sort(byCode);
  }

  /**
   * The unit's own tags plus, for each active condition, `condition.<name>`
   * and its tags; sorted and distinct.
   * @returns {string[]}
   */
  effectiveTags() {
    const tags = new Set(this.#tags);
    for (const definition of this.#activeDefinitions()) {
      tags.add(`condition.${definition.name}`);
      for (const tag of definition.tags) {
        tags.add(tag);
      }
    }
    return [...tags].sort(byCode);
  }

  /**
   * The unit's own modifiers, then each active condition's `modifiers`, in
   * name order of the conditions. Used for resolution, checks, damage dealt,
   * and damage taken.
   * @returns {Modifier[]}
   */
  effectiveModifiers() {
    return [...this.#modifiers, ...this.#activeDefinitions().flatMap((d) => d.modifiers)];
  }

  /**
   * Each active condition's `incoming` modifiers, in name order of the
   * conditions: they apply to an actor's check in an action targeting this unit.
   * @returns {Modifier[]}
   */
  incomingModifiers() {
    return this.#activeDefinitions().flatMap((d) => d.incoming);
  }

  /**
   * Add a condition, unless the unit already has it or its effective tags
   * include one of the condition's `blocked_by` tags.
   * @param {string} name
   * @returns {boolean} Whether the condition was added.
   * @throws {SpecError} `unknown_condition` (subject: name) if the template
   *   does not define it.
   */
  addCondition(name) {
    const definition = this.#template.conditions.get(name);
    if (definition === undefined) {
      throw new SpecError(ErrorCode.UNKNOWN_CONDITION, null, undefined, name);
    }
    if (this.#conditions.includes(name)) {
      return false;
    }
    const tags = new Set(this.effectiveTags());
    if (definition.blockedBy.some((tag) => tags.has(tag))) {
      return false;
    }
    this.#conditions.push(name);
    return true;
  }

  /**
   * Remove one of the unit's own conditions; those active only through
   * `includes` cannot be removed on their own.
   * @param {string} name
   * @returns {boolean} Whether it was removed.
   */
  removeCondition(name) {
    const index = this.#conditions.indexOf(name);
    if (index < 0) {
      return false;
    }
    this.#conditions.splice(index, 1);
    return true;
  }

  // -- Operations -----------------------------------------------------------

  /**
   * Resolve stats, then resource bounds, then clamp resource amounts.
   * @returns {UnitResolution}
   * @throws {SpecError} As spec/units.md defines for resolution; the unit is unchanged.
   */
  resolve() {
    const outcomes = this.#block.resolve(this.effectiveModifiers());
    /** @type {Map<string, number>} */
    const values = new Map([...outcomes].map(([name, outcome]) => [name, outcome.value]));
    /** @type {Map<string, [number, number, number]>} */
    const bounds = new Map();
    for (const res of this.#current.keys()) {
      const [minimumExpr, maximumExpr] = this.#bounds(res);
      const minimum = noNegativeZero(evaluateDiceFree(minimumExpr, values, res));
      const maximum = noNegativeZero(evaluateDiceFree(maximumExpr, values, res));
      if (minimum > maximum || maximum - minimum > MAX_SAFE_INTEGER) {
        throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, res);
      }
      let initial = maximum;
      const definition = this.#template.resources.get(res);
      if ((this.#current.get(res) ?? null) === null && definition?.initial) {
        initial = evaluateDiceFree(definition.initial, values, res);
      }
      bounds.set(res, [minimum, maximum, initial]);
    }
    /** @type {Map<string, ResourceState>} */
    const states = new Map();
    for (const [res, [minimum, maximum, initial]] of bounds) {
      const before = this.#current.get(res) ?? null;
      const current = noNegativeZero(Math.max(minimum, Math.min(before ?? initial, maximum)));
      this.#current.set(res, current);
      states.set(res, new ResourceState(current, minimum, maximum));
    }
    return new UnitResolution(outcomes, states);
  }

  /**
   * The resolved stat values, by name.
   * @returns {Map<string, number>}
   */
  variables() {
    return new Map([...this.resolve().stats].map(([name, outcome]) => [name, outcome.value]));
  }

  /**
   * Add amount (negative to spend) to a resource, clamped to its bounds.
   * @param {string} name
   * @param {number} amount
   * @returns {ResourceChange}
   * @throws {SpecError} `unknown_resource`, a resolution error, `invalid_amount`, or `overflow`.
   */
  changeResource(name, amount) {
    const resource = this.#resource(name);
    return this.#record(name, resource.change(amount));
  }

  /**
   * Set a resource's amount, clamped to its bounds.
   * @param {string} name
   * @param {number} amount
   * @returns {ResourceChange}
   * @throws {SpecError} `unknown_resource`, a resolution error, `invalid_amount`, or `overflow`.
   */
  setResource(name, amount) {
    const resource = this.#resource(name);
    return this.#record(name, resource.set(amount));
  }

  /**
   * Make the template's check called name, through this unit's check pipeline.
   *
   * The unit's stats are the check's variables; `variables` replace stats of
   * the same name. The unit's effective modifiers come before `modifiers`.
   *
   * @param {string} name
   * @param {object} [options]
   * @param {number | null} [options.targetNumber]
   * @param {Iterable<Modifier>} [options.modifiers]
   * @param {Map<string, number> | Record<string, number> | null} [options.variables]
   * @param {RandomSource} [options.rng] Defaults to a new SystemRandom.
   * @returns {CheckResult}
   * @throws {SpecError} `unknown_check`, a resolution error, or a check error.
   */
  check(name, { targetNumber = null, modifiers = [], variables, rng } = {}) {
    const definition = this.#template.checks.get(name);
    if (definition === undefined) {
      throw new SpecError(ErrorCode.UNKNOWN_CHECK, null, undefined, name);
    }
    const allModifiers = [...this.effectiveModifiers(), ...modifiers];
    const merged = this.variables();
    mergeVariables(merged, variables);
    const request = new CheckRequest({
      name,
      roll: definition.roll.text,
      tags: definition.tags,
      targetNumber,
      comparator: definition.comparator,
      modifiers: allModifiers,
      variables: merged,
    });
    return this.#pipelines.check.resolve(request, rng);
  }

  /**
   * Perform the action called name against target. See "Actions" in
   * spec/units.md.
   *
   * For an action with a check, the check and any damage go through this
   * unit's pipelines, with its stats as variables (`variables` replace them)
   * and its effective modifiers, then the target's incoming modifiers (check
   * only), then `modifiers`. For a save action the target makes the save
   * through its own check pipeline, with its stats and its effective
   * modifiers, then `modifiers`. The target takes damage through its own
   * intake pipeline; if the action lands, its conditions are added to the target.
   *
   * @param {string} name
   * @param {Unit} target
   * @param {object} [options]
   * @param {Iterable<Modifier>} [options.modifiers]
   * @param {Map<string, number> | Record<string, number> | null} [options.variables]
   * @param {RandomSource} [options.rng] Used for the check, the damage, and
   *   the intake; defaults to a new SystemRandom.
   * @returns {ActionResult}
   * @throws {SpecError} `unknown_action`, a resolution error,
   *   `unknown_condition`, `unknown_variable` (subject: the action) if the
   *   target lacks the `against` stat, a `dc` error (subject: the action),
   *   `unknown_check` for a save the target lacks, or a check, damage, or
   *   intake error.
   */
  act(name, target, { modifiers = [], variables, rng } = {}) {
    const action = this.actions.get(name);
    if (action === undefined) {
      throw new SpecError(ErrorCode.UNKNOWN_ACTION, null, undefined, name);
    }
    const source = rng ?? new SystemRandom();
    const merged = this.variables();
    const targetValues = target.variables();
    const targetConditions = target.template.conditions;
    for (const condition of action.conditions) {
      if (!targetConditions.has(condition)) {
        throw new SpecError(ErrorCode.UNKNOWN_CONDITION, null, undefined, condition);
      }
    }
    mergeVariables(merged, variables);
    const callModifiers = [...modifiers];
    const ownModifiers = this.effectiveModifiers();
    let check;
    let lands;
    let halve = false;
    if (action.save !== null) {
      const dc = evaluateDiceFree(action.save.dc, merged, name);
      const checkName = action.save.check;
      const definition = target.template.checks.get(checkName);
      if (definition === undefined) {
        throw new SpecError(ErrorCode.UNKNOWN_CHECK, null, undefined, checkName);
      }
      const request = new CheckRequest({
        name: checkName,
        roll: definition.roll.text,
        tags: [...definition.tags, ...this.effectiveTags().map((tag) => `vs.${tag}`)],
        targetNumber: dc,
        comparator: definition.comparator,
        modifiers: [...target.effectiveModifiers(), ...callModifiers],
        variables: targetValues,
      });
      check = target.pipelines.check.resolve(request, source);
      lands = check.success === false;
      halve = check.success === true && action.onSuccess === OnSuccess.HALF;
    } else {
      const definition = /** @type {import("./templates.js").CheckDefinition} */ (action.check);
      let targetNumber = null;
      if (action.against !== null) {
        const value = targetValues.get(action.against);
        if (value === undefined) {
          throw new SpecError(ErrorCode.UNKNOWN_VARIABLE, null, undefined, name);
        }
        targetNumber = value;
      }
      const request = new CheckRequest({
        name,
        roll: definition.roll.text,
        tags: [...definition.tags, ...target.effectiveTags().map((tag) => `vs.${tag}`)],
        targetNumber,
        comparator: definition.comparator,
        modifiers: [...ownModifiers, ...target.incomingModifiers(), ...callModifiers],
        variables: merged,
      });
      check = this.#pipelines.check.resolve(request, source);
      lands = check.success !== false;
    }
    const parts = action.damage.filter((p) => p.when === null || check.tags.includes(p.when));
    let damage = null;
    let intake = null;
    if (parts.length > 0 && (lands || halve)) {
      damage = this.#pipelines.damage.resolve(
        new DamageRequest({
          name,
          parts: parts.map((p) => new DamagePart(p.type, p.roll.text, p.tags)),
          tags: check.tags,
          modifiers: [...ownModifiers, ...callModifiers],
          variables: merged,
        }),
        source,
      );
      const instances = damage.parts.map((p) => new DamageInstance(p.type, halve ? Math.floor(p.amount / 2) : p.amount));
      intake = target.takeDamage(instances, { tags: damage.tags, rng: source });
    }
    /** @type {string[]} */
    const added = [];
    if (lands) {
      for (const condition of action.conditions) {
        if (target.addCondition(condition)) {
          added.push(condition);
        }
      }
    }
    return new ActionResult(check, damage, intake, added);
  }

  /**
   * Take damage through this unit's intake pipeline. See "Taking damage" in
   * spec/units.md.
   *
   * @param {readonly (DamageInstance | {type: string, amount: number})[]} instances
   * @param {object} [options]
   * @param {Iterable<string>} [options.tags] Names describing the damage, such as `critical_hit`.
   * @param {RandomSource} [options.rng] For rolls hooks make; defaults to a new SystemRandom.
   * @returns {IntakeResult}
   * @throws {SpecError} `invalid_definition` (subject: the unit's id) if the
   *   template has no damage entry or tags are not names; `invalid_amount`
   *   for an invalid instance; a resolution error; `overflow`; or a hook's error.
   */
  takeDamage(instances, { tags = [], rng } = {}) {
    if (this.#template.damage === null || !validTags(tags)) {
      throw new SpecError(ErrorCode.INVALID_DEFINITION, null, undefined, this.#id);
    }
    const parsed = DamageInstance.parseAll(instances);
    return this.#pipelines.intake.resolve(this, this.resolve(), parsed, { tags, rng: rng ?? new SystemRandom() });
  }

  /**
   * Add a modifier after the existing ones.
   * @param {Modifier} modifier
   * @throws {TypeError} If modifier is not a {@link Modifier}.
   */
  addModifier(modifier) {
    if (!(modifier instanceof Modifier)) {
      throw new TypeError("modifier must be a Modifier");
    }
    this.#modifiers.push(modifier);
  }

  /**
   * Remove the first modifier with id; return whether one was removed.
   * @param {string} id
   * @returns {boolean}
   */
  removeModifier(id) {
    const index = this.#modifiers.findIndex((m) => m.id === id);
    if (index < 0) {
      return false;
    }
    this.#modifiers.splice(index, 1);
    return true;
  }

  /** The unit's own data, as spec/units.md defines; does not resolve. */
  toJSON() {
    /** @type {Record<string, any>} */
    const resources = {};
    for (const [res, current] of this.#current) {
      const entry = this.#entries.get(res);
      /** @type {Record<string, any>} */
      const data = {};
      if (entry !== undefined) {
        if (entry.maximum !== null) {
          data.maximum = entry.maximum.text;
        }
        if (entry.minimum !== null) {
          data.minimum = entry.minimum.text;
        }
      }
      if (current !== null) {
        data.current = current;
      }
      if (entry !== undefined || current !== null) {
        resources[res] = data;
      }
    }
    return {
      id: this.#id,
      name: this.#name,
      tags: [...this.#tags],
      stats: toObject(this.#stats),
      resources,
      actions: toObject(this.#actions),
      modifiers: this.#modifiers.map((m) => m.toJSON()),
      conditions: [...this.#conditions],
    };
  }

  // -- Internals ------------------------------------------------------------

  /**
   * The definitions of the active conditions, in name order.
   * @returns {import("./templates.js").ConditionDefinition[]}
   */
  #activeDefinitions() {
    const definitions = this.#template.conditions;
    return this.activeConditions().map(
      (name) => /** @type {import("./templates.js").ConditionDefinition} */ (definitions.get(name)),
    );
  }

  /**
   * The bound expressions of a resource: the entry's where given, else the
   * template definition's.
   * @param {string} res
   * @returns {[Expression, Expression]}
   */
  #bounds(res) {
    const definition = this.#template.resources.get(res);
    const entry = this.#entries.get(res);
    const minimum = entry?.minimum ?? definition?.minimum ?? Expression.parse("0");
    // Validated on creation: an entry without a definition has a maximum.
    const maximum = /** @type {Expression} */ (entry?.maximum ?? definition?.maximum);
    return [minimum, maximum];
  }

  /**
   * Check the name, resolve, and return an engine resource with the
   * resource's resolved state.
   * @param {string} name
   * @returns {Resource}
   */
  #resource(name) {
    if (!this.#current.has(name)) {
      throw new SpecError(ErrorCode.UNKNOWN_RESOURCE, null, undefined, name);
    }
    const state = /** @type {ResourceState} */ (this.resolve().resources.get(name));
    return new Resource({ maximum: state.maximum, current: state.current, minimum: state.minimum });
  }

  /**
   * Write a resource change back to the unit.
   * @param {string} name
   * @param {ResourceChange} change
   * @returns {ResourceChange}
   */
  #record(name, change) {
    this.#current.set(name, change.after);
    return change;
  }
}

/**
 * Set call variables over resolved stat values.
 * @param {Map<string, number>} merged
 * @param {Map<string, number> | Record<string, number> | null | undefined} variables
 */
function mergeVariables(merged, variables) {
  const extra = variables instanceof Map ? [...variables] : Object.entries(variables ?? {});
  for (const [key, value] of extra) {
    merged.set(key, value);
  }
}
