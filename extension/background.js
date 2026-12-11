// OmaWeb: paints pages with OmaWeb's compiled Catppuccin userstyles, and runs
// Dark Reader's engine (MIT, darkreader.org) on pages no style covers.
//
// The OmaWeb plugin compiles the styles for the active Omarchy theme. A small
// native host (omaweb-host) hands this worker the style index and the CSS, and
// tells it when a theme switch or `omaweb enable/disable` rebuilt them, so open
// tabs repaint without a reload. Matching follows Stylus' rules: domain, URL
// prefix, exact URL, and regexp against the whole URL.
//
// Two engines, each with its own switch in OmaWeb's config. "styles" is the
// userstyles above. "reader" is Dark Reader's dynamic engine, packed into this
// extension as darkreader.js and given the theme's colors; the host says
// which pages it may paint (not ones kept unthemed) and hands Dark Reader's
// own fix for each site. A page gets one engine, never both.

const HOST = "io.github.alxwolfenstein97.omaweb";

let port = null;
let gen = null;
let blocks = null; // [{file, matches: [{type, value}]}] for enabled styles
let engines = {styles: true, reader: false};
let readerTheme = null;
const readerCache = new Map(); // url -> Promise<{paint, fix}>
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
    engines = msg.engines || {styles: true, reader: false};
    readerTheme = msg.readerTheme || null;
    cssCache.clear();
    readerCache.clear();
    waiting.splice(0).forEach((resolve) => resolve());
    // Engine switches can turn painting on for tabs that had none: visit all.
    if (changed) paintOpenTabs();
  } else if (msg.type === "reader") {
    const req = requests.get(msg.id);
    if (!req) return;
    requests.delete(msg.id);
    req.resolve({paint: !!msg.paint, fix: msg.fix || null});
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

function readerFor(url) {
  if (!engines.reader || !readerTheme || !/^(https?|file):/.test(url)) {
    return Promise.resolve({paint: false});
  }
  if (!readerCache.has(url)) {
    readerCache.set(url, new Promise((resolve) => {
      if (!port) return resolve({paint: false});
      const id = ++nextId;
      requests.set(id, {resolve, parts: []});
      port.postMessage({type: "reader", id, url});
    }));
    // Single-page apps visit many URLs; keep the cache small.
    if (readerCache.size > 200) readerCache.delete(readerCache.keys().next().value);
  }
  return readerCache.get(url);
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
  const hit = blocks.filter((block) => block.matches.some((rule) => matches(rule, url, host)));
  // OmaWeb fixes for styled pages only count where a Catppuccin style paints.
  if (!hit.some((block) => !block.fix)) return "";
  const files = hit.map((block) => block.file);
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

// Runs in the page's isolated world, next to darkreader.js. Dark Reader
// fetches cross-origin stylesheets and images to read them; the page itself
// may not, so those requests go through this worker, which may.
function readerOn(theme, fix) {
  const DR = globalThis.DarkReader;
  if (!DR) return false;
  if (!globalThis.__omawebFetch) {
    globalThis.__omawebFetch = true;
    DR.setFetchMethod((url) => new Promise((resolve, reject) => {
      chrome.runtime.sendMessage({omaweb: "fetch", url}, (reply) => {
        if (chrome.runtime.lastError || !reply || !reply.ok) {
          reject(new Error("OmaWeb could not fetch " + url));
          return;
        }
        const bin = atob(reply.body);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        resolve(new Response(new Blob([bytes], {type: reply.type || ""})));
      });
    }));
  }
  DR.enable(theme, fix || undefined);
  return true;
}

function readerOff() {
  if (globalThis.DarkReader && globalThis.DarkReader.isEnabled()) globalThis.DarkReader.disable();
  return true;
}

function readerLoaded() {
  return !!globalThis.DarkReader;
}

async function paintReader(target, wanted, before) {
  if (!wanted) {
    if (before && before.reader) {
      await chrome.scripting.executeScript({target, func: readerOff, injectImmediately: true});
    }
    return "";
  }
  const key = JSON.stringify([readerTheme, wanted.fix]);
  if (before && before.reader === key) return key;
  const [{result: loaded} = {}] = await chrome.scripting.executeScript(
    {target, func: readerLoaded, injectImmediately: true});
  if (!loaded) {
    await chrome.scripting.executeScript({target, files: ["darkreader.js"], injectImmediately: true});
  }
  await chrome.scripting.executeScript(
    {target, func: readerOn, args: [readerTheme, wanted.fix], injectImmediately: true});
  return key;
}

async function paint(tabId, frameId, url, {fresh}) {
  const key = tabId + ":" + frameId;
  const before = fresh ? null : injected.get(key);
  const css = await cssForUrl(url);
  const answer = css ? {paint: false} : await readerFor(url);
  const wanted = answer.paint ? answer : null;
  const readerKey = wanted ? JSON.stringify([readerTheme, wanted.fix]) : "";
  if (before && before.css === css && (before.reader || "") === readerKey) {
    before.url = url;
    return;
  }
  const imports = (css.match(IMPORT) || []).join("\n");
  const body = css.replace(IMPORT, "");
  const target = {tabId, frameIds: [frameId]};
  let reader = "";
  try {
    if (css || (before && before.css)) {
      await chrome.scripting.executeScript({target, func: adopt, args: [body], injectImmediately: true});
    }
    if (imports !== (before ? before.imports || "" : "")) {
      if (imports) await chrome.scripting.insertCSS({target, css: imports, origin: "AUTHOR"});
      if (before && before.imports) await chrome.scripting.removeCSS({target, css: before.imports, origin: "AUTHOR"});
    }
    reader = await paintReader(target, wanted, before);
  } catch (e) {
    // Not ready yet (or a page extensions may not touch); onDOMContentLoaded retries.
    injected.delete(key);
    return;
  }
  if (css || reader) injected.set(key, {tabId, frameId, url, css, imports, reader});
  else injected.delete(key);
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

// Dark Reader's fetches from pages (see readerOn). Only this extension's own
// scripts can send messages here; pages cannot.
function toBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let out = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    out += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(out);
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || msg.omaweb !== "fetch" || typeof msg.url !== "string") return false;
  if (!/^(https?|data):/.test(msg.url)) {
    sendResponse({ok: false});
    return false;
  }
  fetch(msg.url, {credentials: "omit", cache: "force-cache"})
    .then(async (res) => {
      if (!res.ok) return sendResponse({ok: false});
      const type = res.headers.get("content-type") || "";
      sendResponse({ok: true, type, body: toBase64(await res.arrayBuffer())});
    })
    .catch(() => sendResponse({ok: false}));
  return true;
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
