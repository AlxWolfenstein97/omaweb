// The check that a style really painted its page (checkStyle in
// extension/background.js), run on a stand-in page of one flat color.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const source = readFileSync(join(root, "extension/background.js"), "utf8");
const start = source.indexOf("function checkStyle(");
const code = source.slice(start, source.indexOf("\n}\n", start) + 2);

// Does the check call the page a miss?
function missed(page, roles, twins, base) {
  const sheet = {};
  let failed = false;
  let fill = "";
  const hex = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const ctx = {
    clearRect() {}, fillRect() {},
    set fillStyle(c) { fill = c; },
    getImageData: () => ({ data: /^#[0-9a-f]{6}$/i.test(fill) ? [...hex(fill), 255] : [0, 0, 0, 0] }),
  };
  const el = { tagName: "DIV", parentElement: null };
  const world = {
    globalThis: { __omawebSheet: sheet },
    document: {
      adoptedStyleSheets: [sheet], readyState: "complete", documentElement: el,
      createElement: () => ({ getContext: () => ctx }), elementFromPoint: () => el,
    },
    getComputedStyle: () => ({ backgroundColor: page, colorScheme: "light" }),
    chrome: { runtime: { sendMessage: async () => { failed = true; } } },
    setTimeout: (f) => f(), innerWidth: 1280, innerHeight: 900,
    location: { origin: "https://example.com" }, addEventListener() {},
  };
  new Function(...Object.keys(world), `${code}; return checkStyle;`)(...Object.values(world))(roles, twins, base);
  return failed;
}

const cases = [
  ["White: a page in its white base", "#ffffff", ["#ffffff", "#000000"], "#ffffff", false],
  ["Lupine: a page in its near-white base", "#fafafa", ["#fafafa", "#383a42"], "#fafafa", false],
  ["White: a page left dark", "#0f0f0f", ["#ffffff", "#6e6e6e"], "#ffffff", true],
  ["Latte: a page in its base", "#eff1f5", ["#eff1f5", "#4c4f69"], "#eff1f5", false],
  ["Latte: a page left white", "#ffffff", ["#eff1f5", "#4c4f69"], "#eff1f5", true],
  ["a dark theme with white text: a page left white", "#ffffff", ["#101010", "#ffffff"], "#101010", true],
  ["a dark theme: a page in its base", "#101010", ["#101010", "#ffffff"], "#101010", false],
];
let bad = 0;
for (const [name, page, roles, base, want] of cases) {
  const got = missed(page, roles, [], base);
  if (got !== want) { bad += 1; console.error(`style check: ${name}: ${got ? "missed" : "passed"}, expected ${want ? "a miss" : "a pass"}`); }
}
if (bad) process.exit(1);
console.log(`style check: ${cases.length} cases ok`);
