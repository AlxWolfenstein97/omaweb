// OmaWeb: paints pages with OmaWeb's compiled Catppuccin userstyles.
//
// The OmaWeb plugin compiles the styles for the active Omarchy theme. A small
// native host (omaweb-host) hands this worker the style index and the CSS, and
// tells it when a theme switch or `omaweb enable/disable` rebuilt them, so open
// tabs repaint without a reload. Matching follows Stylus' rules: domain, URL
// prefix, exact URL, and regexp against the whole URL.

const HOST = "io.github.alxwolfenstein97.omaweb";

let port = null;
let gen = null;
let blocks = null; // [{file, matches: [{type, value}]}] for enabled styles
let waiting = [];
const cssCache = new Map(); // file -> Promise<string>
const requests = new Map(); // id -> {resolve, parts}
let nextId = 0;
const injected = new Map(); // "tab:frame" -> {tabId, frameId, url, css}

function connect() {
  try {
    port = chrome.runtime.connectNative(HOST);
  } catch (e) {
    port = null;
    setTimeout(connect, 5000);
    return;
  }
  port.onMessage.addListener(onHostMessage);
  port.onDisconnect.addListener(() => {
    port = null;
    for (const req of requests.values()) req.resolve("");
    requests.clear();
    setTimeout(connect, 5000);
  });
}

function onHostMessage(msg) {
  if (msg.type === "index") {
    const changed = gen !== null && msg.gen !== gen;
    gen = msg.gen;
    blocks = msg.blocks || [];
    cssCache.clear();
    waiting.splice(0).forEach((resolve) => resolve());
    if (changed) repaintAll();
  } else if (msg.type === "css") {
    const req = requests.get(msg.id);
    if (!req) return;
    req.parts.push(msg.css || "");
    if (msg.last) {
      requests.delete(msg.id);
      req.resolve(req.parts.join(""));
    }
  }
}

function ready() {
  if (blocks) return Promise.resolve();
  return new Promise((resolve) => {
    waiting.push(resolve);
    // Without the host there is nothing to paint; never hold a page forever.
    setTimeout(resolve, 3000);
  });
}

function cssFor(file) {
  if (!cssCache.has(file)) {
    cssCache.set(file, new Promise((resolve) => {
      if (!port) return resolve("");
      const id = ++nextId;
      requests.set(id, {resolve, parts: []});
      port.postMessage({type: "css", id, file});
    }));
  }
  return cssCache.get(file);
}

function matches(rule, url, host) {
  const value = String(rule.value || "");
  switch (rule.type) {
    case "domain": {
      const domain = value.toLowerCase().replace(/^\*\./, "");
      return host === domain || host.endsWith("." + domain);
    }
    case "prefix":
      return url.startsWith(value);
    case "url":
      return url === value || url.split("#")[0] === value;
    case "regexp":
      try {
        return new RegExp("^(?:" + value + ")$").test(url);
      } catch (e) {
        return false;
      }
    default:
      return false;
  }
}

async function cssForUrl(url) {
  await ready();
  if (!blocks || !/^(https?|file):/.test(url)) return "";
  let host = "";
  try {
    host = new URL(url).hostname.toLowerCase();
  } catch (e) {
    return "";
  }
  const files = blocks
    .filter((block) => block.matches.some((rule) => matches(rule, url, host)))
    .map((block) => block.file);
  if (!files.length) return "";
  return (await Promise.all(files.map(cssFor))).join("\n");
}

// The style goes into a constructed sheet adopted after the page's own sheets,
// as Stylus does, so it wins ties of equal specificity the way the userstyles
// expect (GitHub's explicit dark mode is one). insertCSS sheets come before
// the page's and lose those ties. Constructed sheets ignore @import, so the
// imports (Catppuccin's syntax-highlighting palettes) still go in through
// insertCSS; they mark their rules !important, so their order doesn't matter.
const IMPORT = /@import\s[^;]*;/g;

function adopt(css) {
  const key = "__omawebSheet";
  let sheet = globalThis[key];
  if (!css) {
    if (sheet) document.adoptedStyleSheets = document.adoptedStyleSheets.filter((s) => s !== sheet);
    return true;
  }
  if (!sheet) sheet = globalThis[key] = new CSSStyleSheet();
  sheet.replaceSync(css);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets.filter((s) => s !== sheet), sheet];
  return true;
}

async function paint(tabId, frameId, url, {fresh}) {
  const key = tabId + ":" + frameId;
  const before = fresh ? null : injected.get(key);
  const css = await cssForUrl(url);
  if (before && before.css === css) {
    before.url = url;
    return;
  }
  const imports = (css.match(IMPORT) || []).join("\n");
  const body = css.replace(IMPORT, "");
  const target = {tabId, frameIds: [frameId]};
  try {
    await chrome.scripting.executeScript({target, func: adopt, args: [body], injectImmediately: true});
    if (imports !== (before ? before.imports : "")) {
      if (imports) await chrome.scripting.insertCSS({target, css: imports, origin: "AUTHOR"});
      if (before && before.imports) await chrome.scripting.removeCSS({target, css: before.imports, origin: "AUTHOR"});
    }
  } catch (e) {
    // Not ready yet (or a page extensions may not touch); onDOMContentLoaded retries.
    injected.delete(key);
    return;
  }
  if (css) injected.set(key, {tabId, frameId, url, css, imports});
  else injected.delete(key);
}

function repaintAll() {
  for (const entry of [...injected.values()]) {
    paint(entry.tabId, entry.frameId, entry.url, {fresh: false});
  }
}

// A new document starts clean; paint it as early as the browser allows.
chrome.webNavigation.onCommitted.addListener(({tabId, frameId, url}) => {
  paint(tabId, frameId, url, {fresh: true});
});
// Single-page apps change the URL without a new document.
chrome.webNavigation.onDOMContentLoaded.addListener(({tabId, frameId, url}) => {
  paint(tabId, frameId, url, {fresh: false});
});
chrome.webNavigation.onHistoryStateUpdated.addListener(({tabId, frameId, url}) => {
  paint(tabId, frameId, url, {fresh: false});
});
chrome.tabs.onRemoved.addListener((tabId) => {
  for (const key of [...injected.keys()]) if (key.startsWith(tabId + ":")) injected.delete(key);
});

// Plugin updates repack the extension; pick the new version up promptly.
chrome.runtime.onUpdateAvailable.addListener(() => chrome.runtime.reload());
chrome.runtime.onStartup.addListener(() => chrome.runtime.requestUpdateCheck(() => {}));

// Paint tabs that were already open when the worker (re)started.
async function paintOpenTabs() {
  await ready();
  const tabs = await chrome.tabs.query({});
  for (const tab of tabs) {
    if (!tab.id || !tab.url) continue;
    const frames = await chrome.webNavigation.getAllFrames({tabId: tab.id}).catch(() => null);
    for (const frame of frames || [{frameId: 0, url: tab.url}]) {
      paint(tab.id, frame.frameId, frame.url, {fresh: false});
    }
  }
}

connect();
paintOpenTabs();
