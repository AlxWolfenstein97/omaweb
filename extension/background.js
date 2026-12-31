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
// own fix for each site. A page gets one engine, never two.
//
// Between them sits the remap. Many sites keep their whole palette in CSS
// variables (Tailwind, Material, Primer, most design systems). On a page no
// style covers, the remap reads every color variable on the root, sorts it
// the Catppuccin way (grays by where they sit between the page and its text,
// colors by hue, pale colors as tints of the page) and points it at a theme
// role. A page with too few color variables gets Dark Reader instead.

const HOST = "io.github.alxwolfenstein97.omaweb";

let port = null;
let gen = null;
let blocks = null; // [{file, matches: [{type, value}]}] for enabled styles
let engines = {styles: true, reader: false, remap: false};
let readerTheme = null;
let rolesCss = "";
let styleSkip = []; // [[{type, value}]]: pages a fix keeps the styles off
// host -> true (the remap paints it) or false (too few variables: reader).
// Known hosts skip the wait on their next page.
const remapHosts = new Map();
const REMAP_MIN = 15;
// Pages (origin + path) where a Catppuccin style matched but left most of the
// page off the theme (a logged-out landing page the style was never made
// for): those go to the remap or the reader instead.
const styleMisses = new Map();
const pageKey = (url) => { try { const u = new URL(url); return u.origin + u.pathname; } catch (e) { return url; } };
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
    engines = msg.engines || {styles: true, reader: false, remap: false};
    readerTheme = msg.readerTheme || null;
    rolesCss = msg.rolesCss || "";
    styleSkip = Array.isArray(msg.styleSkip) ? msg.styleSkip : [];
    cssCache.clear();
    readerCache.clear();
    waiting.splice(0).forEach((resolve) => resolve());
    // Engine switches can turn painting on for tabs that had none: visit all.
    if (changed) paintOpenTabs();
  } else if (msg.type === "reader") {
    const req = requests.get(msg.id);
    if (!req) return;
    requests.delete(msg.id);
    req.resolve({paint: !!msg.paint, remap: !!msg.remap,
    remapCss: typeof msg.remapCss === "string" ? msg.remapCss : "", remapForced: !!msg.remapForced,
    fix: msg.fix || null,
    canvas: !!msg.canvas});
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
  if (!(engines.reader && readerTheme) && !engines.remap || !/^(https?|file):/.test(url)) {
    return Promise.resolve({paint: false, remap: false});
  }
  if (!readerCache.has(url)) {
    readerCache.set(url, new Promise((resolve) => {
      if (!port) return resolve({paint: false, remap: false});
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
  if (styleMisses.has(pageKey(url)) && !portFor(url)) return "";
  if (styleSkip.some((rules) => rules.some((rule) => matches(rule, url, host)))) return "";
  const hit = blocks.filter((block) => block.matches.some((rule) => matches(rule, url, host)));
  // OmaWeb fixes for styled pages only count where a Catppuccin style paints,
  // and so do the styles for browser add-ons (overlay), which color only the
  // add-on's markers.
  if (!hit.some((block) => !block.fix && !block.overlay)) return "";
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
  // data-omaweb-styles says a Catppuccin style is on: pages adopt sheets of
  // their own (msn.com, bing.com), so a sheet count can't tell.
  if (!css) {
    if (sheet) document.adoptedStyleSheets = document.adoptedStyleSheets.filter((s) => s !== sheet);
    document.documentElement.removeAttribute("data-omaweb-styles");
    return true;
  }
  if (!sheet) sheet = globalThis[key] = new CSSStyleSheet();
  sheet.replaceSync(css);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets.filter((s) => s !== sheet), sheet];
  document.documentElement.setAttribute("data-omaweb-styles", "");
  return true;
}

// A fetch with limits. The page decides what the recoloring reads (its
// pictures and stylesheets), so a huge, endless or stalled file must cost it
// that one recolor, never the browser its memory: past 5 MiB, or 15 seconds
// after it started, a download is cancelled and nothing of it is kept, and
// only a few run at once. Used by the worker for files from elsewhere, and put
// over fetch() in the pages' isolated world, where Dark Reader and measure()
// read the site's own files; the page's fetch() is another one and stays.
// Injected on its own, so it can use nothing outside itself.
function limitFetch(limits, install) {
  if (install && globalThis.__omawebFetchLimited) return true;
  const {maxBytes = 5 * 1024 * 1024, maxMs = 15000, atOnce = 6, maxWaiting = 400} = limits || {};
  const plain = globalThis.fetch.bind(globalThis);
  const waiting = [];
  let running = 0;
  const read = async (url, options) => {
    const stop = new AbortController();
    const timer = setTimeout(() => stop.abort(), maxMs);
    try {
      const res = await plain(url, {...options, signal: stop.signal});
      if (!res.body) return res;
      if (+res.headers.get("content-length") > maxBytes) throw new Error("too big: " + url);
      const reader = res.body.getReader(), chunks = [];
      let size = 0;
      for (;;) {
        const {done, value} = await reader.read();
        if (done) break;
        size += value.length;
        if (size > maxBytes) throw new Error("too big: " + url);
        chunks.push(value);
      }
      const whole = new Response(new Blob(chunks), {status: res.status, statusText: res.statusText, headers: res.headers});
      // A made Response has neither, and Dark Reader asks for both.
      Object.defineProperty(whole, "url", {value: res.url});
      Object.defineProperty(whole, "redirected", {value: res.redirected});
      return whole;
    } finally {
      clearTimeout(timer);
      stop.abort(); // ends a download given up on; a finished one is past it
    }
  };
  const next = () => {
    while (running < atOnce && waiting.length) {
      const {url, options, resolve, reject} = waiting.shift();
      running++;
      read(url, options).then(resolve, reject).finally(() => { running--; next(); });
    }
  };
  const limited = (url, options) => new Promise((resolve, reject) => {
    if (waiting.length >= maxWaiting) return reject(new Error("too many fetches"));
    waiting.push({url, options, resolve, reject});
    next();
  });
  if (!install) return limited;
  globalThis.fetch = limited;
  globalThis.__omawebFetchLimited = true;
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
  // Already on with this theme and fix: leave it. The worker forgets what
  // it painted when Chrome puts it to sleep, and then asks again on the next
  // in-app navigation; enable() would tear down and rebuild every stylesheet
  // it made, and the page shows its own colors meanwhile (Outlook went light
  // for two seconds on opening a mail).
  // A site that asks Dark Reader to stay away (<meta name="darkreader-lock">,
  // as Spamhaus does) gets no reader, and so none of what OmaWeb lays over
  // the reader either: a band tinted dark on a page left light is worse
  // than either.
  if (document.querySelector('meta[name="darkreader-lock"]')) return false;
  // The page below the body. A page that gives <html> no color is painted
  // in its body's color to the bottom of the window: that's how browsers fill
  // the canvas. Dark Reader gives <html> the theme's base, so on a short page
  // whose body maps to another shade (GitLab's own dark mode, near-black, to
  // crust) the body ends halfway down and base fills the rest, a seam the site
  // never had. Where <html> still shows the reader's plain base, it's made
  // see-through again and the browser fills the window from the body. Inline
  // and !important, as only that outranks the reader's rule (it sits in a
  // cascade layer); a stylesheet would also be read and recolored by the
  // reader. readerOff undoes it (both run in the page, so each carries its
  // own copy of what it needs).
  function matchCanvas(theme) {
    const root = document.documentElement;
    const old = globalThis.__omawebCanvas;
    if (old) {
      old.observer.disconnect();
      old.timers.forEach(clearTimeout);
      old.restore();
      globalThis.__omawebCanvas = null;
    }
    const plain = theme.mode === 1 ? theme.darkSchemeBackgroundColor : theme.lightSchemeBackgroundColor;
    const m = /^#?([0-9a-f]{6})$/i.exec(plain || "");
    if (!m) return;
    const n = parseInt(m[1], 16);
    const base = `rgb(${n >> 16}, ${(n >> 8) & 255}, ${n & 255})`;
    let was = null; // the page's own inline background-color on <html>, while ours is set
    const restore = () => {
      if (!was) return;
      if (was[0]) root.style.setProperty("background-color", was[0], was[1]);
      else root.style.removeProperty("background-color");
      was = null;
    };
    let observer = null;
    const sync = () => {
      const body = document.body;
      if (!body) return;
      // Read <html> as the reader left it, without ours.
      restore();
      const own = getComputedStyle(root).backgroundColor;
      const want = getComputedStyle(body).backgroundColor;
      // A narrow body (a centered column) on a page that colors <html>
      // itself keeps its sides: only a body as wide as the window is the page.
      const wide = body.offsetWidth >= root.clientWidth * 0.9;
      if (own === base && /^rgb\(/.test(want) && wide && want !== base) {
        was = [root.style.getPropertyValue("background-color"), root.style.getPropertyPriority("background-color")];
        root.style.setProperty("background-color", "transparent", "important");
      }
      // Our own writes aren't news.
      if (observer) observer.takeRecords();
    };
    // The reader paints over a moment, and pages switch their own themes by
    // a class or style on <html> or <body>.
    let queued = false;
    observer = new MutationObserver(() => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => { queued = false; sync(); });
    });
    const watch = {attributes: true, attributeFilter: ["class", "style"]};
    observer.observe(root, watch);
    if (document.body) observer.observe(document.body, watch);
    const timers = [0, 500, 2000, 5000].map((t) => setTimeout(() => {
      if (document.body) observer.observe(document.body, watch);
      sync();
    }, t));
    globalThis.__omawebCanvas = {observer, timers, restore};
  }
  // A page that was dark to begin with, on a light theme: the accent patch
  // mirrors its grays (theme.omawebDarkPage). Its own background is read with
  // the reader's stylesheets off for that moment, all in one task, so nothing
  // shows; on first paint the body may not be there yet, so again once it is
  // and once the page has loaded, and the reader starts again if it was.
  function wasDark() {
    const body = document.body;
    if (!body) return false;
    const mine = [...document.querySelectorAll("style.darkreader")].map((el) => el.sheet).filter(Boolean);
    mine.forEach((sheet) => { sheet.disabled = true; });
    let rgb = null;
    for (const el of [body, document.documentElement]) {
      const m = /rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?\)/.exec(getComputedStyle(el).backgroundColor);
      if (m && (m[4] == null || +m[4] >= 0.5)) { rgb = m.slice(1, 4).map(Number); break; }
    }
    mine.forEach((sheet) => { sheet.disabled = false; });
    return !!rgb && (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255 < 0.25;
  }
  const start = () => {
    const dark = theme.mode === 0 && globalThis.__omawebDarkPage === true;
    const used = dark ? {...theme, omawebDarkPage: true} : theme;
    const asked = JSON.stringify([used, fix || null]);
    if (globalThis.__omawebReaderKey === asked && DR.isEnabled()) return;
    DR.enable(used, fix || undefined);
    globalThis.__omawebReaderKey = asked;
  };
  const recheck = () => {
    if (theme.mode !== 0 || globalThis.__omawebDarkPage === true || !wasDark()) return;
    globalThis.__omawebDarkPage = true;
    start();
  };
  if (theme.mode === 0 && globalThis.__omawebDarkPage !== true && wasDark()) globalThis.__omawebDarkPage = true;
  {
    const dark = theme.mode === 0 && globalThis.__omawebDarkPage === true;
    const same = JSON.stringify([dark ? {...theme, omawebDarkPage: true} : theme, fix || null]);
    if (globalThis.__omawebReaderKey === same && DR.isEnabled()) return true;
  }
  start();
  if (theme.mode === 0 && globalThis.__omawebDarkPage !== true) {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", recheck, {once: true});
    if (document.readyState !== "complete") addEventListener("load", recheck, {once: true});
  }
  matchCanvas(theme);
  // Big colored bands, on a dark theme. Dark Reader darkens a site's brand
  // surfaces (gov.uk's blue band, PayPal's hero, TechCrunch's green) but
  // keeps their hue at full strength, and the accent patch can't tell a
  // band from a button: it only sees colors. Here the size is known. A box
  // at least half the window wide and 120px tall whose background is still
  // a strong color gets Catppuccin's tinted surface for that hue: the role
  // mixed into base, as its styles do for large surfaces. Buttons and badges
  // are smaller and keep their color. Light themes are left alone: a band's
  // white text would vanish on a light tint.
  const old = globalThis.__omawebBands;
  if (old) {
    old.observer.disconnect();
    if (old.onScroll) removeEventListener("scroll", old.onScroll);
    if (old.pictures) clearInterval(old.pictures);
    document.adoptedStyleSheets = document.adoptedStyleSheets.filter((x) => x !== old.sheet);
    for (const el of document.querySelectorAll("[data-omaweb-band]")) {
      try {
        for (const [k, v, pri] of JSON.parse(el.getAttribute("data-omaweb-band-was") || "[]")) {
          if (v) el.style.setProperty(k, v, pri); else el.style.removeProperty(k);
        }
      } catch (e) { /* a page rewrote it; leave the style as it is */ }
      el.removeAttribute("data-omaweb-band"); el.removeAttribute("data-omaweb-band-flat"); el.removeAttribute("data-omaweb-band-was");
    }
    for (const el of document.querySelectorAll("[data-omaweb-backdrop]")) el.removeAttribute("data-omaweb-backdrop");
    globalThis.__omawebBands = null;
  }
  const roles = theme && theme.omawebRoles;
  const parse = (c) => {
    const m = /^#?([0-9a-f]{6})/i.exec(c || "");
    if (!m) return null;
    const n = parseInt(m[1], 16);
    return [n >> 16, (n >> 8) & 255, n & 255];
  };
  const roleFor = (h) => h < 15 || h >= 345 ? "red" : h < 40 ? "peach" : h < 70 ? "yellow"
    : h < 165 ? "green" : h < 195 ? "teal" : h < 320 ? "mauve" : "pink";
  // Any CSS color as sRGB 0-1, or null if mostly see-through: rgb() read
  // directly, the rest (oklab(), oklch(), color(): Tailwind 4 writes these,
  // mdpi.com's blue hero) through a one-pixel canvas.
  // Made on first use.
  let pixel;
  // With its alpha: [r, g, b, a], all 0-1.
  const rgba = (v) => {
    if (!v || v === "transparent") return [0, 0, 0, 0];
    const m = /^rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)$/.exec(v);
    if (m) return [+m[1] / 255, +m[2] / 255, +m[3] / 255, m[4] === undefined ? 1 : +m[4]];
    if (pixel === undefined) pixel = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
    if (!pixel) return null;
    pixel.clearRect(0, 0, 1, 1);
    pixel.fillStyle = "#0000";
    pixel.fillStyle = v;
    pixel.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = pixel.getImageData(0, 0, 1, 1).data;
    return a ? [r / a, g / a, b / a, a / 255] : [0, 0, 0, 0];
  };
  const color = (v) => {
    const c = rgba(v);
    return !c || c[3] < 0.5 ? null : c.slice(0, 3);
  };
  const STOP = /(?:rgba?|hsla?|oklch|oklab|lab|lch|color)\([^()]*\)|#[0-9a-f]{3,8}\b|\btransparent\b/gi;
  const chromaOf = (x) => Math.max(...x) - Math.min(...x);
  if (theme && theme.mode === 1 && roles && roles.base) {
    const base = parse(roles.base);
    const sheet = new CSSStyleSheet();
    const rules = new Set();
    const scan = () => {
      if (!document.body || !DR.isEnabled()) return;
      if (!document.adoptedStyleSheets.includes(sheet)) document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
      const wide = innerWidth * 0.5;
      for (const el of document.body.getElementsByTagName("*")) {
        if (el.offsetWidth < wide || el.offsetHeight < 120 || el.hasAttribute("data-omaweb-band")) continue;
        const st = getComputedStyle(el);
        let c = color(st.backgroundColor);
        // A band drawn as a gradient and nothing under it (linuxmint.com's
        // green hero): every stop solid and strongly colored, it's a band in
        // the first stop's color. A fade (a stop see-through) and anything
        // with a picture in it aren't bands.
        const drawn = !c && st.backgroundImage !== "none" && !/url\(/.test(st.backgroundImage)
          ? (st.backgroundImage.match(STOP) || []).map(rgba) : [];
        if (drawn.length >= 2 && drawn.every((x) => x && x[3] >= 0.5)) {
          const strongest = drawn.reduce((a, x) => chromaOf(x.slice(0, 3)) > chromaOf(a.slice(0, 3)) ? x : a);
          if (chromaOf(strongest.slice(0, 3)) >= 0.2) c = strongest.slice(0, 3);
        }
        // A light fade the reader left light (wix.com's white veil over its
        // headline, its colors set where Dark Reader doesn't look): every
        // stop a pale gray, some of it solid. Its stops become base, each as
        // see-through as it was.
        if (!c && drawn.length >= 2 && drawn.every((x) => x && (x[3] === 0 || (chromaOf(x.slice(0, 3)) < 0.1 && Math.min(...x.slice(0, 3)) > 0.85)))
          && drawn.some((x) => x[3] >= 0.5)) {
          const veil = st.backgroundImage.replace(STOP, (stop) => {
            const x = rgba(stop);
            return `rgba(${base.join(", ")}, ${x ? x[3] : 0})`;
          });
          el.setAttribute("data-omaweb-band", "fade");
          el.setAttribute("data-omaweb-band-was", JSON.stringify(["background-color", "background-image"]
            .map((k) => [k, el.style.getPropertyValue(k), el.style.getPropertyPriority(k)])));
          el.style.setProperty("background-image", veil, "important");
          continue;
        }
        if (!c) continue;
        const [r, g, b] = c;
        const max = Math.max(r, g, b), min = Math.min(r, g, b), chroma = max - min;
        if (chroma < 0.2) continue;
        const h = (max === r ? ((g - b) / chroma + 6) % 6 : max === g ? (b - r) / chroma + 2 : (r - g) / chroma + 4) * 60;
        const role = parse(roles[roleFor(h)]);
        if (!role) continue;
        const hex = base.map((v, i) => Math.round(v + (role[i] - v) * 0.15).toString(16).padStart(2, "0")).join("");
        el.setAttribute("data-omaweb-band", hex);
        // A gradient goes with the color; a picture stays.
        const image = st.backgroundImage;
        const flat = image !== "none" && !/url\(/.test(image);
        if (flat) el.setAttribute("data-omaweb-band-flat", "");
        // Also inline: an !important color in a cascade layer (Tailwind 4's
        // utilities, mdpi.com) beats any unlayered rule, the band sheet's
        // too, but not the element's own style. What was there goes back
        // when the reader goes off.
        el.setAttribute("data-omaweb-band-was", JSON.stringify(["background-color", "background-image"]
          .map((k) => [k, el.style.getPropertyValue(k), el.style.getPropertyPriority(k)])));
        el.style.setProperty("background-color", "#" + hex, "important");
        if (flat) el.style.setProperty("background-image", "none", "important");
        if (!rules.has(hex)) {
          rules.add(hex);
          write();
        }
      }
      // A picture under the page's own words (a hero photo with the headline
      // on it, system76.com/pop): Dark Reader keeps pictures as they are but
      // lightens the words, so a pale photo left them light on light. Like
      // Dark Reader's dimming of background pictures, such a picture is
      // dimmed. Only where it's on screen can the words on it be seen; pictures
      // with nothing written on them stay as they are.
      scanPictures();
    };
    const looked = new WeakSet();
    const scanPictures = () => {
      if (!document.body || !DR.isEnabled()) return;
      const wide = innerWidth * 0.5;
      for (const img of document.body.getElementsByTagName("img")) {
        if (looked.has(img) || img.offsetWidth < wide || img.offsetHeight < 120) continue;
        const box = img.getBoundingClientRect();
        // Off screen either way: a carousel keeps its other slides beside the
        // one shown (dell.com's hero); they're judged when they slide in.
        if (box.bottom < 0 || box.top > innerHeight || box.right <= 0 || box.left >= innerWidth) continue;
        looked.add(img);
        let words = false;
        // Words on it: an element above it with text of its own, or a box
        // above it that holds text and fits on the picture (the points can
        // fall between a headline's lines: dell.com). A fixed layer (a
        // dialog over the whole page) doesn't count, and neither do words in
        // a box with a solid background of its own: they don't sit on the
        // picture (Discord's login card).
        const judged = new Set();
        const carded = (el) => {
          for (let e = el; e && !e.contains(img); e = e.parentElement) {
            const c = rgba(getComputedStyle(e).backgroundColor);
            if (c && c[3] >= 0.9) return true;
          }
          return false;
        };
        const bareWords = (el) => {
          const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
          for (let n = walk.nextNode(), i = 0; n && i < 400; n = walk.nextNode(), i++) {
            const p = n.parentElement;
            if (n.textContent.trim() && p.innerText && p.getClientRects().length && !carded(p)) return true;
          }
          return false;
        };
        const onIt = (el) => {
          if (judged.has(el)) return false;
          judged.add(el);
          if (el.contains(img)) return false;
          if ([...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) return !carded(el);
          const r = el.getBoundingClientRect();
          return r.width <= box.width * 1.05 && r.height <= box.height * 1.05
            && getComputedStyle(el).position !== "fixed" && !!(el.innerText || "").trim() && bareWords(el);
        };
        for (const fy of [0.25, 0.5, 0.75]) {
          for (const fx of [0.25, 0.5, 0.75]) {
            if (words) break;
            const x = box.left + box.width * fx, y = box.top + box.height * fy;
            if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) continue;
            const stack = document.elementsFromPoint(x, y);
            const at = stack.indexOf(img);
            if (at > 0 && stack.slice(0, at).some(onIt)) words = true;
          }
        }
        if (words) img.setAttribute("data-omaweb-backdrop", "");
      }
    };
    const write = () => sheet.replaceSync([...rules].map((x) => `[data-omaweb-band="${x}"]{background-color:#${x}!important}`)
      .concat("[data-omaweb-band-flat]{background-image:none!important}",
        "img[data-omaweb-backdrop]{filter:brightness(.25)!important}").join("\n"));
    write();
    let timer = 0;
    const observer = new MutationObserver(() => { if (!timer) timer = setTimeout(() => { timer = 0; scan(); }, 2000); });
    observer.observe(document.documentElement, {childList: true, subtree: true});
    let scrolled = 0;
    const onScroll = () => { if (!scrolled) scrolled = setTimeout(() => { scrolled = 0; scan(); }, 500); };
    addEventListener("scroll", onScroll, {passive: true});
    // A carousel slides its pictures in with a transform, which neither a
    // scroll nor a new element announces: look again now and then while some
    // picture is still unjudged.
    const pictures = setInterval(scanPictures, 2000);
    globalThis.__omawebBands = {observer, sheet, onScroll, pictures};
    setTimeout(scan, 1500);
  }
  // Words on a dark backdrop, on a light theme. A site's dark hero (forced
  // dark, as firefox.com's is; a dark photo; a dark video's poster) can stay
  // dark under the reader, which knows only colors and leaves pictures be,
  // while the words on it become the theme's dark text: dark on dark. Words
  // whose backdrop (the first thing up from them that paints: a color, a
  // gradient's solid stops, a picture, measured) is dark get base, as
  // Catppuccin puts text on its accents, where that reads better than what
  // they have. A button with its own light background is its own backdrop,
  // so its words stay.
  const prior = globalThis.__omawebOnDark;
  if (prior) {
    prior.stop();
    globalThis.__omawebOnDark = null;
  }
  if (theme && theme.mode === 0 && roles && roles.base) {
    const light = parse(roles.base);
    const lum = ([r, g, b]) => {
      const f = (v) => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
      return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
    };
    const ratio = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    const lightLum = light && lum(light.map((v) => v / 255));
    // A picture's lightness, by url: fetched through the worker (the page
    // may not read a picture from elsewhere), drawn small, averaged.
    const measured = new Map();
    const measure = (url) => {
      if (measured.has(url)) return measured.get(url);
      measured.set(url, null);
      // The page's own pictures it fetches itself, as it loaded them: a site
      // behind Cloudflare (squid-board.org) refuses the worker's request,
      // which carries none of its cookies. Others come through the worker.
      let mine = false;
      try { mine = new URL(url).origin === location.origin; } catch (e) { /* the worker's way */ }
      (mine ? fetch(url, {credentials: "same-origin", cache: "force-cache"}).then((res) => {
        if (!res.ok) throw new Error(url);
        return res.blob();
      }) : new Promise((resolve, reject) => chrome.runtime.sendMessage({omaweb: "fetch", url}, (reply) => {
        if (chrome.runtime.lastError || !reply || !reply.ok) return reject(new Error(url));
        const bin = atob(reply.body);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        resolve(new Blob([bytes], {type: reply.type || ""}));
      }))).then((blob) => createImageBitmap(blob)).then((bmp) => {
        const c = new OffscreenCanvas(16, 16).getContext("2d");
        c.drawImage(bmp, 0, 0, 16, 16);
        const d = c.getImageData(0, 0, 16, 16).data;
        let sum = 0, n = 0;
        for (let i = 0; i < d.length; i += 4) {
          if (d[i + 3] < 128) continue;
          sum += lum([d[i] / 255, d[i + 1] / 255, d[i + 2] / 255]);
          n++;
        }
        // Mostly see-through (a dotted overlay, markmonitor.com's hero):
        // undefined, so the backdrop is read from what's under it.
        measured.set(url, n > 128 ? sum / n : undefined);
        schedule();
      }).catch(() => {});
      return null;
    };
    // A linear-gradient() that runs down (or up) as a function of the
    // height into the box and the box's height, giving [r, g, b, a]; null for
    // any other gradient. Stops without a length, or with one it can't read
    // (calc()), are spread between their neighbours, as CSS does.
    const vertical = (image) => {
      const start = image.indexOf("linear-gradient(");
      if (start < 0) return null;
      let depth = 0, i = start + 16, from = i;
      const parts = [];
      for (; i < image.length; i++) {
        const ch = image[i];
        if (ch === "(") depth++;
        else if (ch === ")") { if (depth-- === 0) break; }
        else if (ch === "," && depth === 0) { parts.push(image.slice(from, i).trim()); from = i + 1; }
      }
      parts.push(image.slice(from, i).trim());
      let up = false;
      if (/^(to |-?[\d.]+(deg|turn|rad|grad))/.test(parts[0])) {
        const d = parts.shift();
        if (d === "to top" || /^0(deg|turn|rad|grad)?$/.test(d)) up = true;
        else if (d !== "to bottom" && d !== "180deg" && d !== "0.5turn") return null;
      }
      const stops = [];
      for (const part of parts) {
        const m = /^((?:rgba?|hsla?|oklch|oklab|lab|lch|color)\([^()]*\)|#[0-9a-f]{3,8}\b|transparent)\s*(.*)$/i.exec(part);
        if (!m) return null;
        const c = rgba(m[1]);
        if (!c) return null;
        const at = /^(-?[\d.]+)(px|%)/.exec(m[2]);
        stops.push({c, at: at ? [+at[1], at[2]] : null});
      }
      if (stops.length < 2) return null;
      return (y, h) => {
        const pos = stops.map((x) => x.at ? (x.at[1] === "%" ? x.at[0] * h / 100 : x.at[0]) : null);
        if (pos[0] === null) pos[0] = 0;
        if (pos[pos.length - 1] === null) pos[pos.length - 1] = h;
        for (let k = 1; k < pos.length; k++) {
          if (pos[k] !== null) { if (pos[k] < pos[k - 1]) pos[k] = pos[k - 1]; continue; }
          let j = k;
          while (pos[j] === null) j++;
          for (let q = k; q < j; q++) pos[q] = pos[k - 1] + (pos[j] - pos[k - 1]) * (q - k + 1) / (j - k + 1);
        }
        const t = up ? h - y : y;
        if (t <= pos[0]) return stops[0].c;
        for (let k = 1; k < pos.length; k++) {
          if (t > pos[k]) continue;
          const f = pos[k] === pos[k - 1] ? 1 : (t - pos[k - 1]) / (pos[k] - pos[k - 1]);
          return stops[k].c.map((v, n) => v + (stops[k - 1].c[n] - v) * (1 - f));
        }
        return stops[stops.length - 1].c;
      };
    };
    // What an element itself paints behind its words, as a lightness (or,
    // for a gradient running down, the gradient, read per word), or
    // undefined if it paints nothing (look further up), or null if it
    // paints something not known yet (a picture still being measured).
    const own = (el) => {
      const st = getComputedStyle(el);
      const c = color(st.backgroundColor);
      const image = st.backgroundImage;
      const url = /url\(\s*["']?([^"')]+)/.exec(image);
      if (url) {
        const m = measure(new URL(url[1], location.href).href);
        if (m !== undefined) return m;
      }
      if (image !== "none") {
        // A gradient running down the box (most heroes': firefox.com's goes
        // dark blue to light at its foot) is read where the words are; one
        // any other way, by its solid stops.
        const down = vertical(image);
        // Where the gradient is see-through, the box's own color is what
        // shows (squid-board.org's tabs: a faint sheen over a solid color).
        if (down) return {el, down, fill: c ? lum(c) : undefined};
        const solid = (image.match(STOP) || []).map(rgba).filter((x) => x && x[3] >= 0.5);
        if (solid.length) return solid.reduce((a, x) => a + lum(x.slice(0, 3)), 0) / solid.length;
      }
      if (c) return lum(c);
      // A picture laid behind the words in a big box: an <img>, or a
      // <video> with a poster, nearly as big as the box.
      if (el.offsetWidth >= innerWidth * 0.5 && el.offsetHeight >= 120) {
        const box = el.getBoundingClientRect();
        for (const m of el.querySelectorAll("img, video[poster]")) {
          const r = m.getBoundingClientRect();
          if (r.width * r.height < box.width * box.height * 0.8) continue;
          const src = m.tagName === "VIDEO" ? m.poster : m.currentSrc || m.src;
          if (!src || src.startsWith("data:")) continue;
          const seen = measure(src);
          if (seen !== undefined) return seen;
        }
      }
      return undefined;
    };
    const was = "data-omaweb-ondark-was";
    const giveBack = (el) => {
      try {
        const [v, pri] = JSON.parse(el.getAttribute(was));
        if (v) el.style.setProperty("color", v, pri); else el.style.removeProperty("color");
      } catch (e) { /* a page rewrote it; leave the style as it is */ }
      el.removeAttribute(was);
    };
    const scan = () => {
      if (!document.body || !DR.isEnabled() || !light) return;
      // Each element's backdrop: its own, or its parent's. Asked once a scan.
      const known = new Map();
      const under = (el) => {
        if (!el || el === document.documentElement) return null;
        if (known.has(el)) return known.get(el);
        let v = own(el);
        if (v === undefined) v = under(el.parentElement);
        known.set(el, v);
        return v;
      };
      // A gradient's lightness where the words are; where it's see-through
      // there, what's under it.
      const at = (v, el) => {
        if (!v || typeof v !== "object") return v;
        const box = v.el.getBoundingClientRect(), r = el.getBoundingClientRect();
        const c = v.down(r.top + r.height / 2 - box.top, box.height);
        if (c[3] >= 0.5) return lum(c.slice(0, 3));
        return v.fill !== undefined ? v.fill : at(under(v.el.parentElement), el);
      };
      for (const el of document.body.getElementsByTagName("*")) {
        if (!el.offsetWidth) continue;
        // Words changed before, whose backdrop has since turned light (a
        // tab's own background fading in as it's picked, squid-board.org's
        // nav), get their color back.
        if (el.hasAttribute(was)) {
          const behind = at(under(el), el);
          if (typeof behind === "number" && behind > 0.25) giveBack(el);
          continue;
        }
        if (![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
        const dark = at(under(el), el);
        if (dark === null || dark === undefined || dark > 0.25) continue;
        const ink = color(getComputedStyle(el).color);
        if (!ink) continue;
        const now = ratio(lum(ink), dark);
        if (now >= 3 || ratio(lightLum, dark) < now * 1.5) continue;
        el.setAttribute(was, JSON.stringify([el.style.getPropertyValue("color"), el.style.getPropertyPriority("color")]));
        el.style.setProperty("color", roles.base, "important");
      }
    };
    let timer = 0;
    const schedule = () => { if (!timer) timer = setTimeout(() => { timer = 0; scan(); }, 500); };
    const observer = new MutationObserver(() => { if (!timer) timer = setTimeout(() => { timer = 0; scan(); }, 2000); });
    observer.observe(document.documentElement, {childList: true, subtree: true});
    addEventListener("scroll", schedule, {passive: true});
    const first = setTimeout(scan, 1500);
    // Once more when the page has settled: backgrounds that fade in.
    const late = setTimeout(scan, 5000);
    globalThis.__omawebOnDark = {stop: () => {
      observer.disconnect();
      removeEventListener("scroll", schedule);
      clearTimeout(first);
      clearTimeout(late);
      clearTimeout(timer);
      for (const el of document.querySelectorAll("[" + was + "]")) giveBack(el);
    }};
  }
  return true;
}

function readerOff() {
  if (globalThis.DarkReader && globalThis.DarkReader.isEnabled()) globalThis.DarkReader.disable();
  globalThis.__omawebReaderKey = null;
  const onDark = globalThis.__omawebOnDark;
  if (onDark) {
    onDark.stop();
    globalThis.__omawebOnDark = null;
  }
  const canvas = globalThis.__omawebCanvas;
  if (canvas) {
    canvas.observer.disconnect();
    canvas.timers.forEach(clearTimeout);
    canvas.restore();
    globalThis.__omawebCanvas = null;
  }
  const bands = globalThis.__omawebBands;
  if (bands) {
    bands.observer.disconnect();
    if (bands.onScroll) removeEventListener("scroll", bands.onScroll);
    if (bands.pictures) clearInterval(bands.pictures);
    document.adoptedStyleSheets = document.adoptedStyleSheets.filter((x) => x !== bands.sheet);
    for (const el of document.querySelectorAll("[data-omaweb-band]")) {
      try {
        for (const [k, v, pri] of JSON.parse(el.getAttribute("data-omaweb-band-was") || "[]")) {
          if (v) el.style.setProperty(k, v, pri); else el.style.removeProperty(k);
        }
      } catch (e) { /* a page rewrote it; leave the style as it is */ }
      el.removeAttribute("data-omaweb-band"); el.removeAttribute("data-omaweb-band-flat"); el.removeAttribute("data-omaweb-band-was");
    }
    for (const el of document.querySelectorAll("[data-omaweb-backdrop]")) el.removeAttribute("data-omaweb-backdrop");
    globalThis.__omawebBands = null;
  }
  return true;
}

function styleMissedHere() {
  return globalThis.__omawebStyleMissed === location.origin;
}

function readerLoaded() {
  return !!globalThis.DarkReader;
}

// Runs in the page (isolated world). Reads the root's color variables as the
// browser resolves them and points each at a theme role. Returns how many it
// remapped; below `min` it paints nothing and the page goes to the reader.
function remapPage(roles, min, extra) {
  const key = "__omawebRemap";
  const old = globalThis[key];
  const root = document.documentElement;
  if (old) document.adoptedStyleSheets = document.adoptedStyleSheets.filter((s) => s !== old);
  root.removeAttribute("data-omaweb-page");
  if (!roles) return 0;
  const ctx = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
  const rgba = (c) => {
    ctx.fillStyle = "#010203";
    ctx.fillStyle = c;
    if (ctx.fillStyle === "#010203" && !/^#010203$/i.test(c)) return null;
    ctx.clearRect(0, 0, 1, 1);
    ctx.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
    return {r, g, b, a: a / 255};
  };
  const lum = (c) => {
    const x = c && rgba(c);
    return !x || x.a < 0.5 ? null : (0.2126 * x.r + 0.7152 * x.g + 0.0722 * x.b) / 255;
  };
  // The background under a grid of points: the topmost opaque one, or the
  // browser's own canvas when nothing on the page has a background.
  const canvasColor = () => /dark/.test(getComputedStyle(root).colorScheme) ? "#121212" : "#ffffff";
  const backgrounds = () => {
    const found = [];
    for (let y = 60; y < innerHeight; y += 120) {
      for (let x = 40; x < innerWidth; x += 160) {
        let c = null;
        for (let el = document.elementFromPoint(x, y); el; el = el.parentElement) {
          if (/^(img|video|canvas|svg|picture|iframe)$/i.test(el.tagName)) { c = ""; break; }
          const st = getComputedStyle(el);
          // A gradient paints over the color: judge by its first stop.
          const stop = /gradient/.test(st.backgroundImage)
            && (st.backgroundImage.match(/(rgba?|color|oklch|oklab|hsla?)\([^()]*\)|#[0-9a-f]{3,8}\b/i) || [])[0];
          if (stop && lum(stop) != null) { c = stop; break; }
          // A see-through layer (a modal's dimming backdrop) is a shade over
          // the page, not its color: look through to what's under it. LuCI's
          // login puts one over everything.
          const own = rgba(st.backgroundColor);
          if (lum(st.backgroundColor) != null && own && own.a >= 0.9) { c = st.backgroundColor; break; }
        }
        if (c !== "") found.push(c || canvasColor());
      }
    }
    if (!found.length) found.push(lum(getComputedStyle(root).backgroundColor) != null
      ? getComputedStyle(root).backgroundColor : canvasColor());
    return found;
  };
  // Is the page light or dark? The median of those backgrounds.
  const votes = backgrounds().map((c) => lum(c) ?? 1);
  votes.sort((a, b) => a - b);
  const light = votes[Math.floor(votes.length / 2)] >= 0.5;
  const bgL = light ? 1 : 0.07, fgL = light ? 0.1 : 0.93;
  const RAMP = [["crust", -0.06], ["mantle", -0.03], ["base", 0], ["surface0", 0.1], ["surface1", 0.17],
    ["surface2", 0.25], ["overlay0", 0.35], ["overlay1", 0.45], ["overlay2", 0.55], ["subtext0", 0.68],
    ["subtext1", 0.8], ["text", 1]];
  const hue = (h) => h < 15 || h >= 345 ? "red" : h < 40 ? "peach" : h < 70 ? "yellow"
    : h < 165 ? "green" : h < 195 ? "teal" : h < 320 ? "accent" : "pink";
  const cs = getComputedStyle(root);
  const out = [];
  for (let i = 0; i < cs.length && out.length < 4000; i++) {
    const name = cs[i];
    if (!name.startsWith("--") || name.startsWith("--omaweb-") || name.startsWith("--darkreader")) continue;
    const v = cs.getPropertyValue(name).trim();
    if (!v || v.length > 80 || v.includes("var(") || v.includes(",") && !/^(rgb|hsl)a?\(/i.test(v)) continue;
    if (!/^(#[0-9a-f]{3,8}|(rgb|hsl)a?\(|oklch\(|oklab\(|lab\(|lch\(|color\(|white$|black$)/i.test(v)) continue;
    const c = rgba(v);
    if (!c || c.a === 0) continue;
    const r = c.r / 255, g = c.g / 255, b = c.b / 255;
    const max = Math.max(r, g, b), mn = Math.min(r, g, b), l = (max + mn) / 2, d = max - mn;
    const s = d ? (l > 0.5 ? d / (2 - max - mn) : d / (max + mn)) : 0;
    const h = !d ? 0 : (max === r ? (g - b) / d + (g < b ? 6 : 0) : max === g ? (b - r) / d + 2 : (r - g) / d + 4) * 60;
    const t = (l - bgL) / (fgL - bgL);
    let val;
    if (s < 0.2 || l < 0.06 || l > 0.97) {
      val = `var(--omaweb-${RAMP.reduce((a, x) => Math.abs(x[1] - t) < Math.abs(a[1] - t) ? x : a)[0]})`;
    } else if (t < 0.3) {
      val = `color-mix(in srgb, var(--omaweb-${hue(h)}) ${t < 0.12 ? 12 : 22}%, var(--omaweb-base))`;
    } else {
      val = `var(--omaweb-${hue(h)})`;
    }
    if (c.a < 0.999) val = `rgb(from ${val} r g b / ${Math.round(c.a * 1000) / 1000})`;
    out.push(`${name}:${val} !important`);
  }
  if (out.length < min) return out.length ? -out.length : 0;
  const sheet = globalThis[key] || (globalThis[key] = new CSSStyleSheet());
  // What the browser draws itself (an input or select a page leaves
  // unstyled, scrollbars, checkboxes) follows color-scheme, which the page
  // set for its own colors: in the theme's mode, or a dark theme keeps white
  // fields with light text in them (wattpad.com's search box).
  const baseHex = /--omaweb-base:\s*#([0-9a-f]{6})/i.exec(roles);
  const scheme = baseHex ? (lum("#" + baseHex[1]) >= 0.5 ? "light" : "dark") : "";
  sheet.replaceSync(`${roles}\n:root, :root > body { ${out.join(";")} }\n`
    + (scheme ? `:root { color-scheme: ${scheme} !important }\n` : "") + (extra || ""));
  document.adoptedStyleSheets = [...document.adoptedStyleSheets.filter((x) => x !== sheet), sheet];
  // Did it take? Plenty of sites define color variables but paint the page
  // with fixed colors. If most of the page's background is still off the
  // theme (not a role, nor a tint close to the theme's background), undo it:
  // Dark Reader does better there.
  const after = getComputedStyle(root);
  const roleColors = ["crust", "mantle", "base", "surface0", "surface1", "surface2", "overlay0", "overlay1",
    "overlay2", "subtext0", "subtext1", "text", "accent", "red", "peach", "yellow", "green", "teal", "pink"]
    .map((r) => rgba(after.getPropertyValue(`--omaweb-${r}`).trim())).filter(Boolean);
  const base = rgba(after.getPropertyValue("--omaweb-base").trim());
  const near = (a, b, d) => Math.abs(a.r - b.r) + Math.abs(a.g - b.g) + Math.abs(a.b - b.b) <= d;
  const offTheme = () => {
    const seen = backgrounds().map(rgba).filter(Boolean);
    const on = seen.filter((c) => roleColors.some((r) => near(c, r, 24)) || (base && near(c, base, 70))).length;
    return seen.length > 0 && on / seen.length < 0.75;
  };
  if (offTheme()) {
    document.adoptedStyleSheets = document.adoptedStyleSheets.filter((x) => x !== sheet);
    return -out.length;
  }
  root.setAttribute("data-omaweb-page", light ? "light" : "dark");
  // Gave up on a later look: the worker hands the page to the reader.
  const failed = () => chrome.runtime.sendMessage({omaweb: "remap-failed"}).catch(() => {});
  // Once the page has settled (app shells draw late), look once more.
  const settle = () => {
    if (globalThis.__omawebRemapSettle) return;
    globalThis.__omawebRemapSettle = true;
    setTimeout(() => {
      globalThis.__omawebRemapSettle = false;
      if (!document.adoptedStyleSheets.includes(sheet) || !globalThis.__omawebRemapOff()) return;
      document.adoptedStyleSheets = document.adoptedStyleSheets.filter((x) => x !== sheet);
      root.removeAttribute("data-omaweb-page");
      failed();
    }, 1500);
  };
  globalThis.__omawebRemapOff = offTheme;
  // Stylesheets that arrive after this (late links, app shells) get another look.
  if (document.readyState !== "complete") {
    if (!globalThis.__omawebRemapLoad) {
      globalThis.__omawebRemapLoad = true;
      addEventListener("load", () => {
        globalThis.__omawebRemapLoad = false;
        if (remapPage(roles, min, extra) <= 0) failed();
      }, {once: true});
    }
  } else {
    settle();
  }
  return out.length;
}

// Runs in the page once a style is in: after the page has loaded and settled,
// is most of its background on the theme? If not, tell the worker.
function checkStyle(roleColors, twinColors = [], baseColor = "") {
  if (globalThis.__omawebStyleCheck) return true;
  globalThis.__omawebStyleCheck = true;
  const run = () => setTimeout(() => {
    globalThis.__omawebStyleCheck = false;
    if (!globalThis.__omawebSheet || !document.adoptedStyleSheets.includes(globalThis.__omawebSheet)) return;
    const ctx = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
    const rgba = (c) => {
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = "#0000";
      ctx.fillStyle = c;
      ctx.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
      return a < 128 ? null : {r, g, b};
    };
    const roles = roleColors.map(rgba).filter(Boolean);
    const twins = twinColors.map(rgba).filter(Boolean);
    const near = (a, b, d) => Math.abs(a.r - b.r) + Math.abs(a.g - b.g) + Math.abs(a.b - b.b) <= d;
    // Nothing painted under a point means the browser's own canvas shows.
    const canvas = /dark/.test(getComputedStyle(document.documentElement).colorScheme)
      ? {r: 18, g: 18, b: 18} : {r: 255, g: 255, b: 255};
    const seen = [];
    for (let y = 60; y < innerHeight; y += 120) {
      for (let x = 40; x < innerWidth; x += 160) {
        let c = null;
        for (let el = document.elementFromPoint(x, y); el; el = el.parentElement) {
          if (/^(img|video|canvas|svg|picture|iframe)$/i.test(el.tagName)) { c = false; break; }
          c = rgba(getComputedStyle(el).backgroundColor);
          if (c) break;
        }
        if (c !== false) seen.push(c || canvas);
      }
    }
    // Styles mix their own shades from the roles: a loose match is fine.
    // Pure white is never a Catppuccin color, though (Latte's base is off-
    // white), so a page left white counts as off the theme in light themes too.
    // Unless the theme's own background is white (Omarchy's White and Lupine):
    // there white is the theme, and every styled page failed this check.
    const isWhite = (c) => c.r >= 250 && c.g >= 250 && c.b >= 250;
    const base = baseColor ? rgba(baseColor) : null;
    const white = (c) => isWhite(c) && !(base && isWhite(base));
    // The made-up twin (a fix painting a site set to the other mode) only
    // counts when exact: fixes paint it as is, and loosely it would pass any
    // plain page of that mode (Google's #f0f4f9 sits by a light twin's base).
    const on = seen.filter((c) => !white(c) && (roles.some((r) => near(c, r, 60))
      || twins.some((r) => near(c, r, 12)))).length;
    if (seen.length >= 10 && on / seen.length < 0.5) {
      // Kept in the page: a single-page app's next in-app address is a new
      // page to the worker, which also forgets when Chrome puts it to sleep.
      globalThis.__omawebStyleMissed = location.origin;
      chrome.runtime.sendMessage({omaweb: "style-failed"}).catch(() => {});
    }
  }, 1500);
  if (document.readyState === "complete") run();
  else addEventListener("load", run, {once: true});
  return true;
}

// Serialized on its own into the page, so it can't call remapPage.
function remapOff() {
  const sheet = globalThis.__omawebRemap;
  if (sheet) document.adoptedStyleSheets = document.adoptedStyleSheets.filter((s) => s !== sheet);
  document.documentElement.removeAttribute("data-omaweb-page");
  return true;
}

async function paintRemap(target, host, ready, extra, forced) {
  // Too early in the page's life to read its variables: wait for the DOM.
  if (!ready) return remapHosts.get(host) ? "wait" : "";
  const [{result: n} = {}] = await chrome.scripting.executeScript(
    {target, func: remapPage, args: [rolesCss, forced ? 0 : REMAP_MIN, extra || ""], injectImmediately: true});
  remapHosts.set(host, n > 0);
  if (remapHosts.size > 500) remapHosts.delete(remapHosts.keys().next().value);
  return n > 0 ? "on" : "";
}

// Runs in the page's own world (a fix said @canvas on): what the page draws
// on 2D canvases takes the theme as it's drawn. Google Docs paints its whole
// page that way, which no stylesheet reaches and Dark Reader can only invert.
// Grays go by lightness onto the theme's ramp from base to text (paper on
// base, ink on text, in light and dark themes alike); colors go to the role
// for their hue (the accent patch's mapping), pale ones as a tint of base;
// alpha stays. Pictures (drawImage), gradients and patterns are left as they
// are. Roles null turns it off. Serialized on its own into the page.
function canvasHook(roles) {
  const live = globalThis.__omawebCanvas;
  if (live) { live.set(roles); return true; }
  const P = CanvasRenderingContext2D.prototype;
  const props = ["fillStyle", "strokeStyle", "shadowColor"];
  const own = {};
  for (const name of props) own[name] = Object.getOwnPropertyDescriptor(P, name);
  if (props.some((name) => !own[name] || !own[name].set)) return false;
  const probe = document.createElement("canvas").getContext("2d");
  const RAMP = ["base", "surface0", "surface1", "surface2", "overlay0", "overlay1",
    "overlay2", "subtext0", "subtext1", "text"];
  const roleFor = (h) => h < 15 || h >= 345 ? "red" : h < 40 ? "peach" : h < 70 ? "yellow"
    : h < 165 ? "green" : h < 195 ? "teal" : h < 320 ? "mauve" : "pink";
  const rgb = (c) => { const n = parseInt(String(c).slice(1, 7), 16); return [n >> 16, (n >> 8) & 255, n & 255]; };
  const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
  let table = null;
  let cache = new Map();
  // Each canvas's paper: what it fills (nearly) its whole area with. The
  // paper is base and grays run from it to text: on light paper (Google
  // Docs' pages) black ink is text, on dark paper (a hero drawn in a
  // site's dark theme) white is, so a canvas the page draws dark keeps its
  // shading under a dark theme and one drawn light is turned over. Until a
  // canvas fills itself it counts as white paper. A page that repaints its
  // background on a theme switch moves the paper with it.
  const paper = new WeakMap();
  const raw = new WeakMap();
  const set = (next) => {
    cache = new Map();
    table = next && RAMP.every((r) => next[r]) ? {
      ramp: RAMP.map((r) => rgb(next[r])),
      base: rgb(next.base),
      role: (name) => next[name] ? rgb(next[name]) : null,
    } : null;
    // Let the page draw again with (or without) the new colors.
    try { dispatchEvent(new Event("resize")); } catch (e) { /* not ours to fail */ }
  };
  const parse = (value) => {
    own.fillStyle.set.call(probe, "#000");
    own.fillStyle.set.call(probe, value);
    const norm = own.fillStyle.get.call(probe);
    let m;
    if ((m = /^#([0-9a-f]{6})$/i.exec(norm))) return [...rgb(norm), 1];
    if ((m = /^rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?\)$/.exec(norm))) {
      return [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]];
    }
    return null;
  };
  const convert = (value, paperL = 1) => {
    if (!table || typeof value !== "string") return value;
    const key = paperL.toFixed(2) + value;
    const hit = cache.get(key);
    if (hit !== undefined) return hit;
    const parsed = parse(value);
    if (!parsed) { cache.set(key, value); return value; }
    const [r, g, b, a] = parsed;
    const max = Math.max(r, g, b) / 255, min = Math.min(r, g, b) / 255;
    const l = (max + min) / 2, d = max - min;
    const s = d === 0 ? 0 : d / (1 - Math.abs(2 * l - 1));
    let out;
    if (s < 0.2 || d < 0.08) {
      // The paper is step 0 (base); the far end from it (black on light
      // paper, white on dark) the last (text).
      const t = paperL >= 0.5 ? (paperL - l) / paperL : (l - paperL) / (1 - paperL);
      const at = Math.max(0, Math.min(1, t)) * (table.ramp.length - 1);
      const i = Math.min(table.ramp.length - 2, Math.floor(at));
      out = mix(table.ramp[i], table.ramp[i + 1], at - i);
    } else {
      const R = r / 255, G = g / 255, B = b / 255;
      let h = max === R ? ((G - B) / d) % 6 : max === G ? (B - R) / d + 2 : (R - G) / d + 4;
      h = (h * 60 + 360) % 360;
      const role = table.role(roleFor(h));
      if (!role) { cache.set(key, value); return value; }
      // Highlighter yellows and pale fills are tints of the page.
      out = l > 0.75 ? mix(role, table.base, Math.min(0.85, (l - 0.75) / 0.25 * 0.85)) : role;
    }
    const result = a >= 1 ? `rgb(${out.join(", ")})` : `rgba(${out.join(", ")}, ${a})`;
    if (cache.size > 2000) cache.clear();
    cache.set(key, result);
    return result;
  };
  const paperOf = (ctx) => (ctx.canvas && paper.get(ctx.canvas)) ?? 1;
  for (const name of props) {
    Object.defineProperty(P, name, {
      configurable: true, enumerable: own[name].enumerable,
      // Reading a color back gives what the page set, not what it was
      // drawn in: pages that parse colors by setting and reading them on a
      // canvas would otherwise convert them twice.
      // After a restore() the drawn value no longer matches and reads as is.
      get() {
        const now = own[name].get.call(this);
        const mine = raw.get(this);
        return mine && mine[name] && mine[name].drawn === now ? mine[name].set : now;
      },
      set(value) {
        let mine = raw.get(this);
        if (!mine) raw.set(this, mine = {});
        own[name].set.call(this, value);
        const set = own[name].get.call(this);
        if (typeof set !== "string" || !table) { mine[name] = null; return; }
        own[name].set.call(this, convert(set, paperOf(this)));
        mine[name] = {set, drawn: own[name].get.call(this)};
      },
    });
  }
  // A fill over (nearly) the whole canvas is its paper: note whether it's
  // dark, and if that changed, convert the fill again before it's drawn.
  const fillRect = P.fillRect;
  if (fillRect) {
    P.fillRect = function (x, y, w, h) {
      const c = this.canvas, mine = raw.get(this);
      const fill = mine && mine.fillStyle && mine.fillStyle.drawn === own.fillStyle.get.call(this)
        ? mine.fillStyle.set : null;
      if (table && c && fill && Math.abs(w * h) >= 0.9 * c.width * c.height) {
        const parsed = parse(fill);
        if (parsed && parsed[3] >= 0.9) {
          const [r, g, b] = parsed;
          const L = Math.round((Math.max(r, g, b) + Math.min(r, g, b)) / 510 * 100) / 100;
          if (L !== paperOf(this)) {
            paper.set(c, L);
            own.fillStyle.set.call(this, convert(fill, L));
            mine.fillStyle.drawn = own.fillStyle.get.call(this);
          }
        }
      }
      return fillRect.call(this, x, y, w, h);
    };
  }
  globalThis.__omawebCanvas = {set};
  set(roles);
  return true;
}

async function paintCanvas(target, roles) {
  await chrome.scripting.executeScript(
    {target, world: "MAIN", func: canvasHook, args: [roles], injectImmediately: true});
}

async function paintReader(target, wanted, before) {
  if (!wanted) {
    if (before && before.reader) {
      await chrome.scripting.executeScript({target, func: readerOff, injectImmediately: true});
      if (before.canvas) await paintCanvas(target, null).catch(() => {});
    }
    return "";
  }
  const key = JSON.stringify([readerTheme, wanted.fix, wanted.canvas]);
  if (before && before.reader === key) return key;
  const [{result: loaded} = {}] = await chrome.scripting.executeScript(
    {target, func: readerLoaded, injectImmediately: true});
  if (!loaded) {
    await chrome.scripting.executeScript({target, files: ["darkreader.js"], injectImmediately: true});
  }
  await chrome.scripting.executeScript(
    {target, func: limitFetch, args: [{}, true], injectImmediately: true});
  await chrome.scripting.executeScript(
    {target, func: readerOn, args: [readerTheme, wanted.fix], injectImmediately: true});
  if (wanted.canvas || (before && before.canvas)) {
    await paintCanvas(target, wanted.canvas && readerTheme ? readerTheme.omawebRoles || null : null).catch(() => {});
  }
  return key;
}

function styleCheck(target) {
  if (!rolesCss) return Promise.resolve();
  // The theme's roles, and its made-up twin's: a fix may paint a site set to
  // the other mode from the twin (--omaweb-light-* or -dark-*).
  const colors = (re) => [...new Set([...rolesCss.matchAll(re)].map((m) => m[1]))];
  const roleColors = colors(/--omaweb-[a-z0-9]+:(#[0-9a-fA-F]{3,8})/g);
  const twinColors = colors(/--omaweb-(?:light|dark)-[a-z0-9]+:(#[0-9a-fA-F]{3,8})/g)
    .filter((c) => !roleColors.includes(c));
  const [base = ""] = colors(/--omaweb-base:(#[0-9a-fA-F]{3,8})/g);
  return chrome.scripting.executeScript({target, func: checkStyle, args: [roleColors, twinColors, base], injectImmediately: true});
}

// A port is a whole theme built for its app, not a style that might be for
// another page: no style check. A single-page app's loading screen (Discord's)
// is off the theme for the check's first look, and the miss stuck.
function portFor(url) {
  let host = "";
  try { host = new URL(url).hostname.toLowerCase(); } catch (e) { return false; }
  return !!blocks && blocks.some((block) => block.port && block.matches.some((rule) => matches(rule, url, host)));
}

async function paint(tabId, frameId, url, {fresh, loaded}) {
  const key = tabId + ":" + frameId;
  const before = fresh ? null : injected.get(key);
  let css = await cssForUrl(url);
  const checked = css && loaded && !portFor(url);
  // An in-app navigation in a page where the style already missed: don't try
  // it again. Each try turns the reader off until the check finds the miss
  // (Outlook, which the Word style claims, went light on every opened mail).
  // A new document checks afresh.
  if (checked && !fresh) {
    const [{result: missed} = {}] = await chrome.scripting.executeScript(
      {target: {tabId, frameIds: [frameId]}, func: styleMissedHere, injectImmediately: true}).catch(() => []);
    if (missed) css = "";
  }
  const answer = css ? {paint: false, remap: false} : await readerFor(url);
  let host = "";
  try { host = new URL(url).hostname.toLowerCase(); } catch (e) { /* not a web page */ }
  const target = {tabId, frameIds: [frameId]};
  // The remap first, where it may paint and the page has the variables.
  let remap = "";
  if (answer.remap && host && (answer.remapForced || remapHosts.get(host) !== false)) {
    try {
      remap = await paintRemap(target, host, loaded, answer.remapCss, answer.remapForced);
    } catch (e) {
      remap = "";
    }
  } else if (before && before.remap) {
    await chrome.scripting.executeScript({target, func: remapOff, injectImmediately: true}).catch(() => {});
  }
  // On a page's first visit, hold the reader until the remap had its look.
  const undecided = answer.remap && host && !loaded && !remapHosts.has(host);
  const wanted = answer.paint && !remap && !undecided ? answer : null;
  const readerKey = wanted ? JSON.stringify([readerTheme, wanted.fix, wanted.canvas]) : "";
  if (before && before.css === css && (before.reader || "") === readerKey && !remap && !before.remap) {
    before.url = url;
    if (checked) await styleCheck(target).catch(() => {});
    return;
  }
  const imports = (css.match(IMPORT) || []).join("\n");
  const body = css.replace(IMPORT, "");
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
    if (checked) await styleCheck(target);
  } catch (e) {
    // Not ready yet (or a page extensions may not touch); onDOMContentLoaded retries.
    injected.delete(key);
    return;
  }
  const canvas = !!(reader && wanted && wanted.canvas);
  if (css || reader || remap) injected.set(key, {tabId, frameId, url, css, imports, reader, remap, canvas});
  else injected.delete(key);
}

// One frame's paints run one after another: a page that loads fast fires
// DOMContentLoaded while its commit paint is still waiting on the host, and
// two paints at once would each judge by the other's half-written state.
const queues = new Map();
function queuePaint(tabId, frameId, url, opts) {
  const key = tabId + ":" + frameId;
  const next = (queues.get(key) || Promise.resolve())
    .then(() => paint(tabId, frameId, url, opts)).catch(() => {});
  queues.set(key, next);
  next.then(() => { if (queues.get(key) === next) queues.delete(key); });
  return next;
}
// A new document starts clean; paint it as early as the browser allows.
chrome.webNavigation.onCommitted.addListener(({tabId, frameId, url}) => {
  injected.delete(tabId + ":" + frameId);
  queuePaint(tabId, frameId, url, {fresh: true, loaded: false});
});
// Single-page apps change the URL without a new document.
chrome.webNavigation.onDOMContentLoaded.addListener(({tabId, frameId, url}) => {
  queuePaint(tabId, frameId, url, {fresh: false, loaded: true});
});
chrome.webNavigation.onHistoryStateUpdated.addListener(({tabId, frameId, url}) => {
  queuePaint(tabId, frameId, url, {fresh: false, loaded: true});
});
chrome.tabs.onRemoved.addListener((tabId) => {
  for (const key of [...injected.keys()]) if (key.startsWith(tabId + ":")) injected.delete(key);
  fetchQueue.drop(tabId);
});

// Dark Reader's fetches from pages (see readerOn). Only this extension's own
// scripts can send messages here; pages cannot.
// The worker's share of the limits (limitFetch has the rest): so many at once
// for one tab, so many for all, and a queue that ends.
const FETCH_LIMITS = {perTab: 6, total: 18, waiting: 400};
const workerFetch = limitFetch({atOnce: FETCH_LIMITS.total}, false);
const fetchQueue = {
  waiting: [],
  running: new Map(), // tab id -> how many of its fetches run now
  total: 0,
  add(tab, job) {
    return new Promise((resolve, reject) => {
      if (this.waiting.filter((x) => x.tab === tab).length >= FETCH_LIMITS.waiting) return reject(new Error("too many fetches"));
      this.waiting.push({tab, job, resolve, reject});
      this.next();
    });
  },
  next() {
    while (this.total < FETCH_LIMITS.total) {
      const i = this.waiting.findIndex((x) => (this.running.get(x.tab) || 0) < FETCH_LIMITS.perTab);
      if (i < 0) return;
      const {tab, job, resolve, reject} = this.waiting.splice(i, 1)[0];
      this.total++;
      this.running.set(tab, (this.running.get(tab) || 0) + 1);
      job().then(resolve, reject).finally(() => {
        this.total--;
        const left = this.running.get(tab) - 1;
        if (left) this.running.set(tab, left); else this.running.delete(tab);
        this.next();
      });
    }
  },
  // A closed tab's waiting fetches are for nobody.
  drop(tab) {
    const gone = this.waiting.filter((x) => x.tab === tab);
    this.waiting = this.waiting.filter((x) => x.tab !== tab);
    for (const x of gone) x.reject(new Error("tab closed"));
  },
};

function toBase64(bytes) {
  let out = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    out += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(out);
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.omaweb === "style-failed" && sender.tab && sender.url) {
    styleMisses.set(pageKey(sender.url), true);
    if (styleMisses.size > 500) styleMisses.delete(styleMisses.keys().next().value);
    queuePaint(sender.tab.id, sender.frameId || 0, sender.url, {fresh: false, loaded: true});
    return false;
  }
  if (msg && msg.omaweb === "remap-failed" && sender.tab && sender.url) {
    try { remapHosts.set(new URL(sender.url).hostname.toLowerCase(), false); } catch (e) { return false; }
    queuePaint(sender.tab.id, sender.frameId || 0, sender.url, {fresh: false, loaded: true});
    return false;
  }
  if (!msg || msg.omaweb !== "fetch" || typeof msg.url !== "string") return false;
  if (!/^(https?|data):/.test(msg.url)) {
    sendResponse({ok: false});
    return false;
  }
  fetchQueue.add(sender.tab ? sender.tab.id : -1, async () => {
    const res = await workerFetch(msg.url, {credentials: "omit", cache: "force-cache"});
    if (!res.ok) return {ok: false};
    const bytes = new Uint8Array(await res.arrayBuffer());
    return {ok: true, type: res.headers.get("content-type") || "", body: toBase64(bytes)};
  }).then(sendResponse, () => sendResponse({ok: false}));
  return true;
});

// Plugin updates repack the extension; pick the new version up promptly.
chrome.runtime.onUpdateAvailable.addListener(() => chrome.runtime.reload());
chrome.runtime.onStartup.addListener(() => chrome.runtime.requestUpdateCheck(() => {}));

// Paint tabs that were already open when the worker (re)started, or all of
// them again for a new theme. The tabs in view first, together; then the
// others one at a time, so a theme switch with many tabs open doesn't
// rebuild every page's colors at once. Tabs Chrome has put to sleep are left:
// they paint as they load. A newer sweep (another switch) ends this one.
let sweep = 0;
const unswept = new Set(); // tab ids the running sweep hasn't reached
async function paintOpenTabs() {
  await ready();
  const mine = ++sweep;
  const tabs = (await chrome.tabs.query({})).filter((tab) => tab.id && tab.url && !tab.discarded);
  unswept.clear();
  for (const tab of tabs) if (!tab.active) unswept.add(tab.id);
  const paintTab = async (tab) => {
    const frames = await chrome.webNavigation.getAllFrames({tabId: tab.id}).catch(() => null);
    return Promise.all((frames || [{frameId: 0, url: tab.url}]).map((frame) =>
      queuePaint(tab.id, frame.frameId, frame.url, {fresh: false, loaded: true})));
  };
  await Promise.all(tabs.filter((tab) => tab.active).map(paintTab));
  for (const tab of tabs) {
    if (sweep !== mine) return;
    if (!unswept.delete(tab.id)) continue;
    await paintTab(tab);
  }
}
// A tab picked while a sweep hasn't reached it yet doesn't wait its turn.
chrome.tabs.onActivated.addListener(async ({tabId}) => {
  if (!unswept.delete(tabId)) return;
  const tab = await chrome.tabs.get(tabId).catch(() => null);
  if (!tab || !tab.url || tab.discarded) return;
  const frames = await chrome.webNavigation.getAllFrames({tabId}).catch(() => null);
  for (const frame of frames || [{frameId: 0, url: tab.url}]) {
    queuePaint(tabId, frame.frameId, frame.url, {fresh: false, loaded: true});
  }
});

connect();
paintOpenTabs();
