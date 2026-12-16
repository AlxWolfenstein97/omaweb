// The canvas hook (extension/background.js canvasHook) on a stand-in 2D
// context: what the page sets as a color is what the theme says.
//   node tests/canvas-hook.mjs extension/background.js
import {readFileSync} from "node:fs";

const src = readFileSync(process.argv[2], "utf8");
const start = src.indexOf("function canvasHook(");
let depth = 0, end = start;
for (let i = src.indexOf("{", start); i < src.length; i++) {
  if (src[i] === "{") depth++;
  else if (src[i] === "}" && --depth === 0) { end = i + 1; break; }
}
const named = {white: "#ffffff", black: "#000000"};
const norm = (v) => {
  v = String(v).trim().toLowerCase();
  if (named[v]) return named[v];
  let m = /^#([0-9a-f]{3})$/.exec(v);
  if (m) return "#" + [...m[1]].map((c) => c + c).join("");
  if (/^#[0-9a-f]{6}$/.test(v)) return v;
  m = /^rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)$/.exec(v);
  if (m) {
    const a = m[4] === undefined ? 1 : +m[4];
    if (a >= 1) return "#" + [m[1], m[2], m[3]].map((n) => (+n).toString(16).padStart(2, "0")).join("");
    return `rgba(${+m[1]}, ${+m[2]}, ${+m[3]}, ${a})`;
  }
  return null; // not a color: the setter ignores it
};
class Ctx {}
for (const name of ["fillStyle", "strokeStyle", "shadowColor"]) {
  Object.defineProperty(Ctx.prototype, name, {
    configurable: true, enumerable: true,
    get() { return this["_" + name] ?? "#000000"; },
    set(v) { if (typeof v !== "string") { this["_" + name] = v; return; } const n = norm(v); if (n) this["_" + name] = n; },
  });
}
Ctx.prototype.fillRect = function () { this.drawn = this._fillStyle; };
globalThis.CanvasRenderingContext2D = Ctx;
globalThis.document = {createElement: () => ({getContext: () => new Ctx()})};
globalThis.dispatchEvent = () => true;
globalThis.Event = class { constructor(t) { this.type = t; } };
const canvasHook = new Function(src.slice(start, end) + "\nreturn canvasHook;")();

const roles = {
  base: "#1e1e2e", surface0: "#313244", surface1: "#45475a", surface2: "#585b70",
  overlay0: "#6c7086", overlay1: "#7f849c", overlay2: "#9399b2", subtext0: "#a6adc8",
  subtext1: "#bac2de", text: "#cdd6f4", red: "#f38ba8", peach: "#fab387", yellow: "#f9e2af",
  green: "#a6e3a1", teal: "#94e2d5", mauve: "#89b4fa", pink: "#f5c2e7",
};
let fail = 0;
const is = (name, got, want) => {
  if (got === want) console.log("ok  " + name);
  else { console.log(`FAIL ${name}: ${got} (wanted ${want})`); fail = 1; }
};
const hex = (c) => "#" + c.match(/\d+/g).slice(0, 3).map((n) => (+n).toString(16).padStart(2, "0")).join("");

is("hook installs", canvasHook(roles), true);
const ctx = new Ctx();
ctx.fillStyle = "#ffffff";
is("white paper is base", ctx._fillStyle, roles.base);
ctx.fillStyle = "#000";
is("black ink is text", ctx._fillStyle, roles.text);
ctx.strokeStyle = "rgb(17, 85, 204)";
is("a link blue is the accent (mauve)", ctx._strokeStyle, roles.mauve);
ctx.fillStyle = "#cc0000";
is("red stays red", ctx._fillStyle, roles.red);
ctx.fillStyle = "#fff2cc";
const pale = ctx._fillStyle;
is("a pale highlight is a tint, not the full role", pale !== roles.yellow && pale !== roles.base, true);
ctx.fillStyle = "rgba(0, 0, 0, 0.5)";
is("alpha stays", /0\.5\)$/.test(ctx._fillStyle || "") || ctx._fillStyle.endsWith("0.5)"), true);
const grad = {gradient: true};
ctx.fillStyle = grad;
is("gradients pass through", ctx.fillStyle, grad);
ctx.fillStyle = "#808080";
const mid = hex(ctx._fillStyle.startsWith("#") ? "rgb(" + ctx._fillStyle.slice(1).match(/../g).map((h) => parseInt(h, 16)).join(",") + ")" : ctx._fillStyle);
is("a middle gray lands mid-ramp", [roles.overlay0, roles.overlay1].includes(mid) || mid > roles.surface2 && mid < roles.subtext0, true);
// Paper: a fill over the whole canvas decides which way grays run.
const sheet = new Ctx();
sheet.canvas = {width: 100, height: 100};
sheet.fillStyle = "#1e1e2e";
sheet.fillRect(0, 0, 100, 100);
is("dark paper is base", sheet.drawn, roles.base);
sheet.fillStyle = "#ffffff";
is("white on dark paper is text", sheet._fillStyle, roles.text);
sheet.fillStyle = "#cc0000";
is("colors keep their role on dark paper", sheet._fillStyle, roles.red);
sheet.fillStyle = "#ffffff";
sheet.fillRect(0, 0, 50, 50);
is("a small fill doesn't move the paper", sheet.drawn, roles.text);
sheet.fillStyle = "#eff1f5";
sheet.fillRect(0, 0, 100, 100);
is("repainted light (a site theme switch): the paper follows", sheet.drawn, roles.base);
sheet.fillStyle = "#4c4f69";
const ink = hex(sheet._fillStyle.startsWith("#") ? "rgb(" + sheet._fillStyle.slice(1).match(/../g).map((h) => parseInt(h, 16)).join(",") + ")" : sheet._fillStyle);
const lum = (h) => { const n = parseInt(h.slice(1), 16); return (n >> 16) + ((n >> 8) & 255) + (n & 255); };
is("dark ink on that light paper is light on the theme", lum(ink) > lum(roles.surface2), true);
ctx.fillStyle = "#1e1e2e";
is("reading back gives what the page set", ctx.fillStyle, "#1e1e2e");
const first = ctx._fillStyle;
ctx.fillStyle = ctx.fillStyle;
is("so setting it again doesn't convert twice", ctx._fillStyle, first);
is("second call updates, not re-hooks", canvasHook(null), true);
ctx.fillStyle = "#ffffff";
is("off: colors pass through", ctx._fillStyle, "#ffffff");
process.exit(fail);
