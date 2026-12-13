// @ts-check
import { describe, test } from "node:test";
import assert from "node:assert/strict";

import { Expression, Modifier, ModifierTarget, Operation, Xoshiro128StarStar, defaultRegistry, resolveCheck, CheckRequest } from "../src/index.js";
import {
  Element,
  LAYOUTS,
  escapeHTML,
  h,
  humanize,
  renderAction,
  renderCheck,
  renderRoll,
  renderStatBlock,
  signed,
  summarizeRoll,
  toDOM,
  toHTML,
} from "../src/html/index.js";

describe("element trees", () => {
  test("text and attribute values are escaped", () => {
    const hostile = `<script>alert("x")</script>&'`;
    assert.equal(
      toHTML(h("p", { title: hostile }, hostile)),
      '<p title="&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;&amp;&#39;">&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;&amp;&#39;</p>',
    );
    assert.equal(escapeHTML("a<b"), "a&lt;b");
  });

  test("children: numbers, nested arrays, and skipped values", () => {
    assert.equal(toHTML(h("ul", null, [h("li", null, 1), [null, false, h("li", null, "two")]], undefined)), "<ul><li>1</li><li>two</li></ul>");
    assert.equal(toHTML(["a", h("br"), "b"]), "a<br>b");
  });

  test("boolean attributes and omitted values", () => {
    assert.equal(toHTML(h("input", { disabled: true, value: 0, hidden: false, name: null })), '<input disabled value="0">');
  });

  test("unsafe trees are refused", () => {
    for (const tag of ["script", "style", "iframe", "Div", "a b", "template"]) {
      assert.throws(() => h(tag), TypeError, tag);
    }
    for (const name of ["onclick", "onload", "style", "srcdoc", "x y", '"']) {
      assert.throws(() => h("a", { [name]: "1" }), TypeError, name);
    }
    for (const url of ["javascript:alert(1)", " JaVaScRiPt:x", "java\tscript:x", "data:text/html,x", "vbscript:x"]) {
      assert.throws(() => h("a", { href: url }), TypeError, url);
    }
    assert.equal(toHTML(h("a", { href: "/page?q=1&r=2" }, "ok")), '<a href="/page?q=1&amp;r=2">ok</a>');
    assert.throws(() => h("br", null, "x"), TypeError);
    assert.throws(() => h("p", null, /** @type {any} */ (true)), TypeError);
  });

  test("elements are frozen", () => {
    const element = h("p", { class: "x" }, "y");
    assert.ok(element instanceof Element && Object.isFrozen(element) && Object.isFrozen(element.children));
  });

  test("toDOM builds the same tree as toHTML, without innerHTML", () => {
    const tree = [h("div", { class: "a", hidden: true }, "x < y", h("br"), h("span", null, 3)), "tail"];
    assert.equal(serializeFake(toDOM(tree, /** @type {any} */ (fakeDocument()))), toHTML(tree));
  });
});

describe("formatting", () => {
  test("signed and humanize", () => {
    assert.deepEqual([signed(3), signed(0), signed(-2)], ["+3", "+0", "-2"]);
    assert.deepEqual([humanize("goblin_warrior"), humanize("size.small"), humanize("x")], ["Goblin warrior", "Size small", "X"]);
  });

  test("summarizeRoll folds dice-free terms and computes averages", () => {
    const v = { mod: 2, pb: 2, neg: -3 };
    const cases = [
      ["1d20 + mod + pb", "1d20 + 4", 4, 14],
      ["1d6 + mod", "1d6 + 2", 2, 5],
      ["2d6 + neg", "2d6 - 3", -3, 4],
      ["neg - 1d4", "-1d4 - 3", -3, -6],
      ["mod * 3", "6", 6, 6],
      ["2d20kh1 + 1", "2d20kh1 + 1", 1, null],
      ["(1d6 + 1) * 2", "((1d6 + 1) * 2)", 0, null],
    ];
    for (const [text, shown, constant, average] of cases) {
      assert.deepEqual(summarizeRoll(text, v), { text: shown, constant, average }, String(text));
    }
    assert.equal(summarizeRoll(Expression.parse("1d8"), new Map()).text, "1d8");
  });
});

describe("result renderers", () => {
  test("renderRoll marks dropped, highest, and lowest dice", () => {
    const result = Expression.parse("4d6kh3").evaluate(new Xoshiro128StarStar(42));
    const html = toHTML(renderRoll(result, { label: "Strength" }));
    assert.match(html, /^<div class="tt-roll"><span class="tt-label">Strength<\/span><code class="tt-expression">4d6kh3<\/code>/);
    assert.equal((html.match(/tt-dropped/g) ?? []).length, result.dice[0].rolls.filter((r) => !r.kept).length);
    assert.ok(html.endsWith(`<output class="tt-total">${result.total}</output></div>`));
  });

  test("renderCheck shows target, outcome, and tags", () => {
    const tag = new Modifier({ id: "t", target: ModifierTarget.tagged("x"), operation: Operation.TAG, value: "lucky" });
    const result = resolveCheck(new CheckRequest({ name: "save.dex", roll: "1d20 + 3", tags: ["x"], targetNumber: 15, modifiers: [tag] }), new Xoshiro128StarStar(42));
    const html = toHTML(renderCheck(result));
    assert.match(html, /^<div class="tt-check tt-success" data-name="save.dex">/);
    assert.match(html, /<span class="tt-label">Save dex<\/span>/);
    assert.match(html, /<span class="tt-target">≥ 15<\/span><span class="tt-outcome">Success<\/span>/);
    assert.match(html, /<li class="tt-tag" data-tag="lucky">Lucky<\/li>/);
    const miss = resolveCheck(new CheckRequest({ name: "c", roll: "1d20", targetNumber: 21 }), new Xoshiro128StarStar(42));
    assert.match(toHTML(renderCheck(miss)), /^<div class="tt-check tt-failure" data-name="c">.*<span class="tt-outcome">Failure<\/span>/);
    const open = resolveCheck(new CheckRequest({ name: "c", roll: "1d20" }), new Xoshiro128StarStar(1));
    assert.match(toHTML(renderCheck(open)), /^<div class="tt-check" data-name="c">/);
    assert.doesNotMatch(toHTML(renderCheck(open)), /tt-target|tt-outcome|tt-tags/);
  });

  test("renderAction: a critical hit with summarized expressions", () => {
    const srd = defaultRegistry().compose("srd52");
    const goblin = srd.unit("goblin_warrior", "goblin");
    const skeleton = srd.unit("skeleton", "skeleton");
    const advantage = new Modifier({ id: "a", target: ModifierTarget.tagged("attack_roll"), operation: Operation.TAG, value: "advantage" });
    const result = goblin.act("scimitar", skeleton, { rng: new Xoshiro128StarStar(4), modifiers: [advantage] });
    const html = toHTML(renderAction(result, { variables: goblin.variables() }));
    assert.match(html, /<code class="tt-expression" title="\(\(\(2d20kh1 \+ ability.dex_mod\) \+ proficiency_bonus\)\)">2d20kh1 \+ 4<\/code>/);
    assert.match(html, /tt-die tt-d20 tt-dropped tt-min">1</);
    assert.match(html, /data-tag="critical_hit">Critical hit/);
    assert.match(html, />2d6 \+ 2<\/code>/);
    assert.match(html, /<li class="tt-change" data-resource="hit_points"><span class="tt-label">Hit points<\/span> <span class="tt-before">13<\/span> → <span class="tt-after">0<\/span><\/li>/);
  });
});

describe("stat blocks", () => {
  const srd = defaultRegistry().compose("srd52");

  test("the srd52 layout renders a Goblin Warrior like its stat block", () => {
    const html = toHTML(renderStatBlock(srd.unit("goblin_warrior", "goblin"), LAYOUTS.srd52));
    assert.match(html, /^<article class="tt-statblock" data-unit="goblin"><header><h3 class="tt-name">Goblin Warrior<\/h3><p class="tt-subtitle">Small, Fey, Goblinoid<\/p><\/header>/);
    assert.match(html, /<dt>AC<\/dt><dd>15<\/dd>.*<dt>Initiative<\/dt><dd>\+2<\/dd>.*<dt>HP<\/dt><dd>10<\/dd>/);
    assert.doesNotMatch(html, /Temp HP|Unarmed|Armor class|Vulnerabilities/);
    assert.match(html, /<tr><th scope="row">Dex<\/th><td>15<\/td><td>\+2<\/td><td>\+2<\/td><\/tr>/);
    assert.match(html, /<strong>Skills<\/strong> Stealth \+6<\/p>/);
    assert.match(html, /<dt>XP<\/dt><dd>50<\/dd>/);
    assert.match(html, /Melee Attack Roll: \+4<\/span>\. <span class="tt-action-hit">Hit: <span class="tt-action-damage" data-type="slashing">5 \(1d6 \+ 2\) Slashing<\/span><span class="tt-action-damage" data-type="slashing"> plus 2 \(1d4\) Slashing if the attack roll has Advantage<\/span>/);
    assert.match(html, /Ranged Attack Roll: \+4/);
  });

  test("defenses, saves, and resources after damage", () => {
    const zombie = srd.unit("zombie", "zombie");
    zombie.changeResource("hit_points", -4);
    zombie.setResource("temporary_hit_points", 3);
    const html = toHTML(renderStatBlock(zombie, LAYOUTS.srd52));
    assert.match(html, /<dt>HP<\/dt><dd>11 \/ 15<\/dd>.*<dt>Temp HP<\/dt><dd>3<\/dd>/);
    assert.match(html, /<strong>Immunities<\/strong> Poison/);
    assert.match(html, /<th scope="row">Wis<\/th><td>6<\/td><td>-2<\/td><td>\+0<\/td>/);
    const skeleton = toHTML(renderStatBlock(srd.unit("skeleton", "s"), LAYOUTS.srd52));
    assert.match(skeleton, /<strong>Vulnerabilities<\/strong> Bludgeoning<\/p><p class="tt-list"><strong>Immunities<\/strong> Poison/);
  });

  test("save actions and conditions", () => {
    const mephit = toHTML(renderStatBlock(srd.unit("ice_mephit", "m"), LAYOUTS.srd52));
    assert.match(mephit, /<span class="tt-action-save" data-check="check.save.con">Constitution Saving Throw: DC 10<\/span>\. <span class="tt-action-hit">Failure: <span class="tt-action-damage" data-type="cold">7 \(3d4\) Cold<\/span> \(half damage on a success\)<\/span>/);
    const centipede = toHTML(renderStatBlock(srd.unit("giant_centipede", "c"), LAYOUTS.srd52));
    assert.match(centipede, /<span class="tt-action-conditions">Conditions: Poisoned<\/span>/);
    const zombie = toHTML(renderStatBlock(srd.unit("zombie", "z"), LAYOUTS.srd52));
    assert.match(zombie, /<p class="tt-subtitle">Medium, Undead<\/p>/);
    assert.match(zombie, /<strong>Immunities<\/strong> Poison<\/p><p class="tt-list"><strong>Condition Immunities<\/strong> Exhaustion, Poisoned<\/p>/);
    const plain = toHTML(renderStatBlock(srd.unit("ice_mephit", "m")));
    assert.match(plain, /Save: DC 10<\/span>\. <span class="tt-action-hit">Damage: .* \(half on a success\)/);
  });

  test("the default layout lists every stat and resource", () => {
    const unit = srd.createUnit({ id: "plain" });
    const html = toHTML(renderStatBlock(unit));
    assert.match(html, /<h3 class="tt-name">Plain<\/h3>/);
    assert.match(html, /<dt>Temporary hit points<\/dt><dd>0<\/dd>/);
    assert.match(html, /<dt>Skill stealth<\/dt><dd>0<\/dd>/);
    assert.match(html, /data-action="unarmed_strike"><dt>Unarmed strike<\/dt><dd><span class="tt-action-check">Check: 1d20 \+ 2 vs Armor class<\/span>/);
  });

  test("layout errors name what is missing", () => {
    const unit = srd.createUnit({ id: "u" });
    assert.throws(() => renderStatBlock(unit, { sections: [{ kind: "properties", items: [{ stat: "nope" }] }] }), /unknown stat "nope"/);
    assert.throws(() => renderStatBlock(unit, { sections: [{ kind: "properties", items: [{ resource: "nope" }] }] }), /unknown resource "nope"/);
    assert.throws(() => renderStatBlock(unit, { sections: [/** @type {any} */ ({ kind: "chart" })] }), /unknown layout section "chart"/);
  });

  test("bundled layouts are frozen", () => {
    assert.ok(Object.isFrozen(LAYOUTS) && Object.isFrozen(LAYOUTS.srd52.sections[1]));
  });
});

// -- A minimal DOM stand-in: records calls and serializes like toHTML. --------

function fakeDocument() {
  const node = (/** @type {string | null} */ tag) => ({
    tag,
    /** @type {[string, string][]} */ attributes: [],
    /** @type {any[]} */ children: [],
    /** @param {string} name @param {string} value */
    setAttribute(name, value) {
      this.attributes.push([name, value]);
    },
    /** @param {any} child */
    appendChild(child) {
      this.children.push(child);
      return child;
    },
  });
  return {
    createDocumentFragment: () => node(null),
    createElement: (/** @type {string} */ tag) => node(tag),
    createTextNode: (/** @type {string} */ text) => ({ text }),
    get innerHTML() {
      throw new Error("innerHTML must not be used");
    },
  };
}

/** @param {any} n @returns {string} */
function serializeFake(n) {
  if ("text" in n) return escapeHTML(n.text);
  const inner = n.children.map(serializeFake).join("");
  if (n.tag === null) return inner;
  const attrs = n.attributes.map(([k, v]) => (v === "" ? ` ${k}` : ` ${k}="${escapeHTML(v)}"`)).join("");
  return n.tag === "br" ? `<${n.tag}${attrs}>` : `<${n.tag}${attrs}>${inner}</${n.tag}>`;
}
