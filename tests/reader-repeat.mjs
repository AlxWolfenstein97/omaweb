// readerOn / readerOff (extension/background.js) with a stand-in Dark Reader:
// asked again for the same theme and fix, the reader is left as it is
// (enable() would rebuild every stylesheet, and the page flashes its own
// colors meanwhile); a new theme or fix, or on after off, applies again; a
// page with <meta name="darkreader-lock"> gets none of it; below a body in
// another shade, <html> takes the body's color.
//   node tests/reader-repeat.mjs extension/background.js
import {readFileSync} from "node:fs";

const src = readFileSync(process.argv[2], "utf8");
const grab = (name) => {
  const start = src.indexOf(`function ${name}(`);
  let depth = 0;
  for (let i = src.indexOf("{", start); i < src.length; i++) {
    if (src[i] === "{") depth++;
    else if (src[i] === "}" && --depth === 0) return src.slice(start, i + 1);
  }
  throw new Error("no " + name);
};
let enabled = false, enables = 0, lastTheme = null;
globalThis.DarkReader = {
  setFetchMethod() {},
  enable(t) { enabled = true; enables++; lastTheme = t; },
  disable() { enabled = false; },
  isEnabled: () => enabled,
};
globalThis.__omawebFetch = true;
let locked = false;
// A page: <html> painted by the reader (htmlBg) unless its inline style says
// otherwise, and a body (bodyBg, bodyWidth). What fills the window is
// <html>'s color, or the body's when <html> is see-through, as in a browser.
const page = {htmlBg: "rgb(30, 30, 46)", bodyBg: "rgb(16, 16, 25)", bodyWidth: 1000};
const inline = new Map();
const html = {clientWidth: 1000, style: {
  setProperty: (k, v, pri = "") => inline.set(k, [v, pri]),
  removeProperty: (k) => inline.delete(k),
  getPropertyValue: (k) => (inline.get(k) || [""])[0],
  getPropertyPriority: (k) => (inline.get(k) || ["", ""])[1],
}};
const body = {get offsetWidth() { return page.bodyWidth; }};
globalThis.document = {readyState: "complete", adoptedStyleSheets: [], querySelectorAll: () => [], documentElement: html, body,
  querySelector: (q) => locked && /darkreader-lock/.test(q) ? {} : null};
globalThis.getComputedStyle = (el) => {
  if (el === body) return {backgroundColor: page.bodyBg};
  const mine = inline.get("background-color");
  // Only an !important inline color outranks the reader's layered rule.
  return {backgroundColor: mine && mine[1] === "important" ? (mine[0] === "transparent" ? "rgba(0, 0, 0, 0)" : mine[0]) : page.htmlBg};
};
let observed = 0;
globalThis.MutationObserver = class { constructor(cb) { this.cb = cb; } observe() { observed++; } disconnect() {} takeRecords() { return []; } };
globalThis.requestAnimationFrame = (f) => f();
const later = [];
globalThis.setTimeout = (f) => { later.push(f); return later.length; };
globalThis.clearTimeout = () => {};
const settle = () => { while (later.length) later.shift()(); };
globalThis.removeEventListener = () => {};
globalThis.addEventListener = () => {};
const {readerOn, readerOff} = new Function(grab("readerOn") + grab("readerOff") + "return {readerOn, readerOff};")();
let fail = 0;
const is = (what, got, want) => {
  const ok = got === want;
  if (!ok) fail = 1;
  console.log(`${ok ? "ok  " : "FAIL"} ${what}${ok ? "" : `: got ${got}, want ${want}`}`);
};
const theme = {mode: 0, brightness: 100}, fix = {css: "a{}"};
readerOn(theme, fix);
is("first call enables", enables, 1);
is("a light theme on a page that was dark: its grays are mirrored", lastTheme.omawebDarkPage, true);
readerOn({...theme}, {...fix});
is("same theme and fix again: left alone", enables, 1);
readerOn(theme, {css: "b{}"});
is("a new fix applies", enables, 2);
readerOn({...theme, brightness: 90}, {css: "b{}"});
is("a new theme applies", enables, 3);
readerOff();
readerOn({...theme, brightness: 90}, {css: "b{}"});
is("on again after off applies", enables, 4);
enabled = false;
readerOn({...theme, brightness: 90}, {css: "b{}"});
is("turned off behind its back: applies", enables, 5);
readerOff();
locked = true;
is("a page that locks Dark Reader out: no reader", readerOn(theme, fix), false);
is("and nothing enabled", enables, 5);
locked = false;
readerOff();
// The canvas below the body.
const dark = {mode: 1, darkSchemeBackgroundColor: "#1e1e2e", lightSchemeBackgroundColor: "#eff1f5"};
const htmlColor = () => { const c = getComputedStyle(html).backgroundColor; return c === "rgba(0, 0, 0, 0)" ? page.bodyBg : c; };
readerOn(dark, null); settle();
is("a body in another shade: <html> takes the body's color", htmlColor(), "rgb(16, 16, 25)");
readerOff();
is("off: <html> back to what the reader paints", htmlColor(), "rgb(30, 30, 46)");
page.bodyBg = "rgba(0, 0, 0, 0)";
readerOn({...dark, brightness: 99}, null); settle();
is("a see-through body: <html> left alone", htmlColor(), "rgb(30, 30, 46)");
readerOff();
page.bodyBg = "rgb(16, 16, 25)"; page.htmlBg = "rgb(40, 40, 60)";
readerOn({...dark, brightness: 98}, null); settle();
is("<html> in a color of its own: left alone", htmlColor(), "rgb(40, 40, 60)");
readerOff();
page.htmlBg = "rgb(30, 30, 46)"; page.bodyWidth = 600;
readerOn({...dark, brightness: 97}, null); settle();
is("a narrow body: its sides left alone", htmlColor(), "rgb(30, 30, 46)");
readerOff();
page.bodyWidth = 1000;
readerOn({mode: 0, darkSchemeBackgroundColor: "#181a1b", lightSchemeBackgroundColor: "#1e1e2e"}, null); settle();
is("a light theme reads its own base", htmlColor(), "rgb(16, 16, 25)");
readerOff();
is("and off undoes it", htmlColor(), "rgb(30, 30, 46)");
html.style.setProperty("background-color", "rgb(1, 2, 3)");
readerOn({...dark, brightness: 96}, null); settle();
is("a page's own inline color on <html>: covered while on", htmlColor(), "rgb(16, 16, 25)");
readerOff();
is("and given back after", html.style.getPropertyValue("background-color") + "/" + html.style.getPropertyPriority("background-color"), "rgb(1, 2, 3)/");
// A page that was light keeps Dark Reader's own light mode.
delete globalThis.__omawebDarkPage;
page.bodyBg = "rgb(250, 250, 250)";
readerOn({mode: 0, brightness: 95}, null); settle();
is("a light theme on a page that was light: as Dark Reader does it", lastTheme.omawebDarkPage, undefined);
readerOff();
process.exit(fail);
