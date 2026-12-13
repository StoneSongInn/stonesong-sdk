// @ts-check
/**
 * A small immutable element tree with two outputs: an escaped HTML string
 * (`toHTML`, any host) and DOM nodes (`toDOM`, browsers). Text is always text:
 * there is no way to insert raw markup, event-handler attributes are refused,
 * and URL attributes refuse script schemes, so rendered data cannot inject
 * markup or code. Element trees are also valid under a Content-Security-Policy
 * without `'unsafe-inline'` (no `style` attributes or `<script>`/`<style>`).
 *
 * @module stonesong-sdk/html/nodes
 */

/** @typedef {string | number | boolean | null | undefined} AttributeValue */
/** @typedef {Element | string | number | null | undefined | false | readonly Child[]} Child */

const NAME = /^[a-z][a-z0-9-]*$/;
const ATTRIBUTE = /^[a-z][a-z0-9-]*$/;
const FORBIDDEN_TAGS = new Set(["script", "style", "iframe", "frame", "object", "embed", "base", "link", "meta", "template"]);
const VOID_TAGS = new Set(["area", "br", "col", "hr", "img", "input", "source", "track", "wbr"]);
const URL_ATTRIBUTES = new Set(["href", "src", "action", "formaction", "poster", "cite"]);
const UNSAFE_URL = /^(?:javascript|vbscript|data):/i;

/** An HTML element: tag name, attributes, and children. Frozen. */
export class Element {
  /**
   * @param {string} tag Lowercase tag name.
   * @param {Readonly<Record<string, AttributeValue>>} [attributes]
   * @param {readonly Child[]} [children]
   */
  constructor(tag, attributes = {}, children = []) {
    if (!NAME.test(tag) || FORBIDDEN_TAGS.has(tag)) {
      throw new TypeError(`element <${tag}> is not allowed`);
    }
    /** @type {Record<string, string | true>} */
    const attrs = {};
    for (const [name, value] of Object.entries(attributes)) {
      if (value === null || value === undefined || value === false) continue;
      checkAttribute(name, value);
      attrs[name] = value === true ? true : String(value);
    }
    const kids = flatten(children);
    if (VOID_TAGS.has(tag) && kids.length > 0) {
      throw new TypeError(`<${tag}> cannot have children`);
    }
    this.tag = tag;
    /** @type {Readonly<Record<string, string | true>>} */
    this.attributes = Object.freeze(attrs);
    /** @type {readonly (Element | string)[]} */
    this.children = Object.freeze(kids);
    Object.freeze(this);
  }
}

/**
 * Creates an element. Children may be elements, strings, numbers, nested
 * arrays, or `null`/`undefined`/`false` (skipped).
 * @param {string} tag
 * @param {Readonly<Record<string, AttributeValue>> | null} [attributes]
 * @param {...Child} children
 * @returns {Element}
 */
export function h(tag, attributes = null, ...children) {
  return new Element(tag, attributes ?? {}, children);
}

/**
 * Escapes text for use in HTML content or a double-quoted attribute value.
 * @param {string} text
 * @returns {string}
 */
export function escapeHTML(text) {
  return String(text).replace(/[&<>"']/g, (c) => ESCAPES[/** @type {keyof typeof ESCAPES} */ (c)]);
}

const ESCAPES = Object.freeze({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" });

/**
 * Serializes a node (or nodes) to an HTML string; every text and attribute
 * value is escaped.
 * @param {Child} node
 * @returns {string}
 */
export function toHTML(node) {
  return flatten([node]).map(serialize).join("");
}

/**
 * Builds DOM nodes with `createElement`, `setAttribute`, and text nodes (never
 * `innerHTML`). Returns a `DocumentFragment`.
 * @param {Child} node
 * @param {Document} [doc] Defaults to the global `document`.
 * @returns {DocumentFragment}
 */
export function toDOM(node, doc = globalThis.document) {
  const fragment = doc.createDocumentFragment();
  for (const child of flatten([node])) {
    fragment.appendChild(build(child, doc));
  }
  return fragment;
}

/**
 * @param {Element | string} node
 * @returns {string}
 */
function serialize(node) {
  if (typeof node === "string") return escapeHTML(node);
  let out = `<${node.tag}`;
  for (const [name, value] of Object.entries(node.attributes)) {
    out += value === true ? ` ${name}` : ` ${name}="${escapeHTML(value)}"`;
  }
  out += ">";
  if (VOID_TAGS.has(node.tag)) return out;
  return `${out}${node.children.map(serialize).join("")}</${node.tag}>`;
}

/**
 * @param {Element | string} node
 * @param {Document} doc
 * @returns {Node}
 */
function build(node, doc) {
  if (typeof node === "string") return doc.createTextNode(node);
  const element = doc.createElement(node.tag);
  for (const [name, value] of Object.entries(node.attributes)) {
    element.setAttribute(name, value === true ? "" : value);
  }
  for (const child of node.children) {
    element.appendChild(build(child, doc));
  }
  return element;
}

/**
 * @param {string} name
 * @param {string | number | true} value
 */
function checkAttribute(name, value) {
  if (!ATTRIBUTE.test(name) || name.startsWith("on") || name === "style" || name === "srcdoc") {
    throw new TypeError(`attribute ${JSON.stringify(name)} is not allowed`);
  }
  // Browsers ignore ASCII whitespace and control characters inside a scheme.
  if (URL_ATTRIBUTES.has(name) && UNSAFE_URL.test(String(value).replace(/[\u0000- ]/g, ""))) {
    throw new TypeError(`unsafe URL in attribute ${JSON.stringify(name)}`);
  }
}

/**
 * @param {readonly Child[]} children
 * @returns {(Element | string)[]}
 */
function flatten(children) {
  /** @type {(Element | string)[]} */
  const out = [];
  for (const child of children) {
    if (child === null || child === undefined || child === false) continue;
    if (Array.isArray(child)) out.push(...flatten(child));
    else if (child instanceof Element) out.push(child);
    else if (typeof child === "string" || typeof child === "number") out.push(String(child));
    else throw new TypeError(`not a node: ${typeof child}`);
  }
  return out;
}
