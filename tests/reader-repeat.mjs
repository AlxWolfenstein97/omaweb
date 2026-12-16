// readerOn / readerOff (extension/background.js) with a stand-in Dark Reader:
// asked again for the same theme and fix, the reader is left as it is
// (enable() would rebuild every stylesheet, and the page flashes its own
// colors meanwhile); a new theme or fix, or on after off, applies again.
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
let enabled = false, enables = 0;
globalThis.DarkReader = {
  setFetchMethod() {},
  enable() { enabled = true; enables++; },
  disable() { enabled = false; },
  isEnabled: () => enabled,
};
globalThis.__omawebFetch = true;
globalThis.document = {adoptedStyleSheets: [], querySelectorAll: () => []};
globalThis.removeEventListener = () => {};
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
process.exit(fail);
