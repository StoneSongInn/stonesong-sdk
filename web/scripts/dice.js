// @ts-check
// Dice roller demo: parses and rolls an expression, newest result first.
import { Expression, SystemRandom, Xoshiro128StarStar } from "../../js/src/index.js";
import { h, renderRoll, toDOM } from "../../js/src/html/index.js";

const EXAMPLES = ["1d20 + 5", "2d20kh1", "4d6kh3", "8d6", "1d%", "max(1d4, 1d4) * 2"];
const MAX_LOG = 50;

const form = /** @type {HTMLFormElement} */ (document.getElementById("roll-form"));
const input = /** @type {HTMLInputElement} */ (form.elements.namedItem("expression"));
const seedInput = /** @type {HTMLInputElement} */ (form.elements.namedItem("seed"));
const log = /** @type {HTMLOListElement} */ (document.getElementById("log"));
const error = /** @type {HTMLElement} */ (document.getElementById("error"));
const examples = /** @type {HTMLElement} */ (document.getElementById("examples"));

for (const text of EXAMPLES) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = text;
  button.addEventListener("click", () => {
    input.value = text;
    rollNow();
  });
  examples.append(button);
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  rollNow();
});

document.getElementById("clear")?.addEventListener("click", () => {
  log.replaceChildren();
  error.textContent = "";
});

function rollNow() {
  error.textContent = "";
  let expression;
  try {
    expression = Expression.parse(input.value);
  } catch (e) {
    error.textContent = describe(e, input.value);
    return;
  }
  const seed = seedInput.value.trim();
  try {
    if (seed !== "" && !/^[0-9]+$/.test(seed)) throw new Error("the seed must be a whole number");
    const rng = seed === "" ? new SystemRandom() : new Xoshiro128StarStar(BigInt(seed));
    const result = expression.evaluate(rng);
    const caption = seed === "" ? null : h("small", null, ` seed ${seed}`);
    log.prepend(toDOM(h("li", null, renderRoll(result), caption)));
    while (log.children.length > MAX_LOG) log.lastElementChild?.remove();
  } catch (e) {
    error.textContent = describe(e, input.value);
  }
}

/**
 * @param {unknown} e
 * @param {string} text
 */
function describe(e, text) {
  if (!(e instanceof Error)) return String(e);
  const position = /** @type {{position?: number | null}} */ (e).position;
  return typeof position === "number" ? `${e.message}: ${text.slice(0, position)}▸${text.slice(position)}` : e.message;
}
