// @ts-check
// Stat block demo: fifth edition monsters (srd52) attacking each other.
import { Modifier, ModifierTarget, Operation, SystemRandom, Xoshiro128StarStar, defaultRegistry } from "../../js/src/index.js";
import { LAYOUTS, h, humanize, renderAction, renderStatBlock, toDOM } from "../../js/src/html/index.js";

/** @typedef {import("../../js/src/units/unit.js").Unit} Unit */

const MAX_LOG = 30;
const ruleset = defaultRegistry().compose("srd52");
const layout = LAYOUTS.srd52;

const byId = (/** @type {string} */ id) => /** @type {HTMLElement} */ (document.getElementById(id));
const attackerSelect = /** @type {HTMLSelectElement} */ (byId("attacker"));
const targetSelect = /** @type {HTMLSelectElement} */ (byId("target"));
const modeSelect = /** @type {HTMLSelectElement} */ (byId("mode"));
const seedInput = /** @type {HTMLInputElement} */ (byId("seed"));
const log = byId("log");

const names = [...ruleset.units.keys()];
for (const select of [attackerSelect, targetSelect]) {
  for (const name of names) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = ruleset.units.get(name)?.name ?? humanize(name);
    select.append(option);
  }
}
attackerSelect.value = "goblin_warrior";
targetSelect.value = "skeleton";

/** @type {{attacker: Unit, target: Unit}} */
const units = { attacker: ruleset.unit(attackerSelect.value, "attacker"), target: ruleset.unit(targetSelect.value, "target") };

// One generator per seed, so a seeded sequence of attacks is reproducible.
/** @type {{seed: string, rng: import("../../js/src/rng/source.js").RandomSource}} */
let random = { seed: "", rng: new SystemRandom() };
function rng() {
  const seed = seedInput.value.trim();
  if (seed !== random.seed) {
    if (seed !== "" && !/^[0-9]+$/.test(seed)) throw new Error("the seed must be a whole number");
    random = { seed, rng: seed === "" ? new SystemRandom() : new Xoshiro128StarStar(BigInt(seed)) };
  }
  return random.rng;
}

function render() {
  byId("attacker-block").replaceChildren(toDOM(renderStatBlock(units.attacker, layout)));
  byId("target-block").replaceChildren(toDOM(renderStatBlock(units.target, layout)));
  const buttons = [...units.attacker.actions.keys()].map((name) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = humanize(name);
    button.addEventListener("click", () => act(name));
    return button;
  });
  byId("actions").replaceChildren(...buttons);
}

/** @param {string} name */
function act(name) {
  const mode = modeSelect.value;
  const modifiers = mode === "" ? [] : [new Modifier({ id: "demo.mode", target: ModifierTarget.tagged("attack_roll"), operation: Operation.TAG, value: mode })];
  let entry;
  try {
    const result = units.attacker.act(name, units.target, { rng: rng(), modifiers });
    entry = h(
      "li",
      null,
      h("strong", null, `${units.attacker.name} → ${units.target.name}`),
      renderAction(result, { label: humanize(name), variables: units.attacker.variables() }),
    );
  } catch (e) {
    entry = h("li", { class: "error" }, e instanceof Error ? e.message : String(e));
  }
  log.prepend(toDOM(entry));
  while (log.children.length > MAX_LOG) log.lastElementChild?.remove();
  render();
}

attackerSelect.addEventListener("change", () => {
  units.attacker = ruleset.unit(attackerSelect.value, "attacker");
  render();
});
targetSelect.addEventListener("change", () => {
  units.target = ruleset.unit(targetSelect.value, "target");
  render();
});
byId("reset").addEventListener("click", () => {
  units.attacker = ruleset.unit(attackerSelect.value, "attacker");
  units.target = ruleset.unit(targetSelect.value, "target");
  render();
});

render();
