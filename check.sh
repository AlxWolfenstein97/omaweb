#!/bin/bash
#
# Hermetic self-check.  Uses throwaway XDG directories and a fake theme, so it
# never reads or writes the user's real OmaWeb state or browser policy.  Safe to run from a checkout or from the installed plugin directory.
#
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bin="$here/bin/omaweb"
fail=0

ok()   { printf '  ok   %s\n' "$1"; }
bad()  { printf '  FAIL %s\n' "$1"; fail=1; }
note() { printf '\n== %s ==\n' "$1"; }

cleanup() {
  [[ -n ${tmp:-} ]] && rm -rf "$tmp"
}
trap cleanup EXIT

note "python syntax"
if python3 -m compileall -q "$here/lib" "$here/bin"; then ok "compileall"; else bad "compileall"; fi

note "catppuccin parity"
real_omarchy="${OMARCHY_PATH:-/usr/share/omarchy}"
if [[ -x $real_omarchy/bin/omarchy-theme-color && -d $real_omarchy/themes/catppuccin ]]; then
  if out=$(python3 "$here/tests/catppuccin_parity.py" "$real_omarchy" "$here/lib" 2>&1); then
    ok "Omarchy's Catppuccin themes rebuild Catppuccin's palette ($(grep -c '^ok' <<<"$out") slots)"
  else
    grep '^FAIL' <<<"$out" || printf '%s\n' "$out" | tail -5
    bad "catppuccin parity"
  fi
else
  printf 'skip catppuccin parity (no Omarchy at %s)\n' "$real_omarchy"
fi

# Resolve lessc *before* redirecting XDG_DATA_HOME, so a normal user install is
# found even though the test uses a throwaway data dir.
lessc="${OMAWEB_LESSC:-}"
if [[ -z $lessc ]]; then
  for candidate in \
    "$(command -v lessc 2>/dev/null || true)" \
    "$HOME/.local/share/omaweb/less/node_modules/.bin/lessc" \
    "$here/node_modules/.bin/lessc"; do
    if [[ -n $candidate && -x $candidate ]]; then lessc="$candidate"; break; fi
  done
fi
if [[ -n $lessc ]]; then ok "lessc: $lessc"; else bad "lessc not found (npm install --prefix ~/.local/share/omaweb/less less@4)"; fi

tmp="$(mktemp -d "${TMPDIR:-/tmp}/omaweb-check.XXXXXX")"
export XDG_CONFIG_HOME="$tmp/config"
export XDG_STATE_HOME="$tmp/state"
export XDG_DATA_HOME="$tmp/data"
export XDG_CACHE_HOME="$tmp/cache"
export OMAWEB_THEME_NAME="omaweb-check-dark"
export OMAWEB_THEME_DIR="$tmp/theme"
[[ -n $lessc ]] && export OMAWEB_LESSC="$lessc"

mkdir -p "$XDG_CONFIG_HOME" "$XDG_STATE_HOME" "$XDG_DATA_HOME" \
         "$XDG_CACHE_HOME/omarchy/omaweb/bundle" "$OMAWEB_THEME_DIR"

# served <style-id>: exit 0 when the native host would hand CSS for that style
# to the extension (enabled in the index, compiled CSS present).
served() {
  python3 - "$here" "$1" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + "/lib")
from omaweb.host import Index
index = Index()
index.load()
files = [b["file"] for b in index.blocks if b["file"].split("/")[1] == sys.argv[2]]
raise SystemExit(0 if files and any(index.css(f).strip() for f in files) else 1)
PY
}

# Prefer the user's cached Catppuccin bundle; only hit the network if absent.
if [[ -f $HOME/.cache/omarchy/omaweb/bundle/import.json ]]; then
  cp "$HOME/.cache/omarchy/omaweb/bundle/import.json" \
     "$XDG_CACHE_HOME/omarchy/omaweb/bundle/import.json"
else
  note "fetch bundle"
  if "$bin" fetch --quiet; then ok "fetched bundle"; else bad "could not fetch bundle"; fi
fi

# From here on HOME is throwaway too, so Dark Reader copies and the like never
# land in the real ~/Downloads.
export HOME="$tmp/realhome"
mkdir -p "$HOME/Downloads"

cat >"$OMAWEB_THEME_DIR/colors.toml" <<'TOML'
mode = "dark"
accent = "#7aa2f7"
selection = "#292e42"
muted = "#414868"
background = "#1a1b26"
dark_background = "#13141c"
darker_background = "#0e0e14"
lighter_background = "#24283b"
foreground = "#a9b1d6"
dark_foreground = "#565f89"
light_foreground = "#b4bee6"
red = "#f7768e"
yellow = "#e0af68"
orange = "#eb927b"
green = "#9ece6a"
cyan = "#449dab"
blue = "#7aa2f7"
magenta = "#ad8ee6"
brown = "#75493d"
TOML

mkdir -p "$XDG_CONFIG_HOME/omaweb"
cat >"$XDG_CONFIG_HOME/omaweb/config.json" <<'JSON'
{
  "theme": "auto",
  "overrides": {},
  "darkreader": {"unthemed": []}
}
JSON

note "compile and publish"
if "$bin" apply --no-fetch --quiet; then ok "apply"; else bad "apply"; fi
if [[ -f $XDG_DATA_HOME/omaweb/index.json ]]; then ok "index.json"; else bad "index.json missing"; fi
if served github; then ok "host serves compiled css"; else bad "host serves no css for github"; fi

note "less guard"
python3 - "$here" "$XDG_CACHE_HOME/omarchy/omaweb/bundle/import.json" <<'PY' || fail=1
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
bundle = pathlib.Path(sys.argv[2])
sys.path.insert(0, str(root / "lib"))
from omaweb import lessc

lib = root / "lib" / "vendor" / "less" / "lib" / "std" / "v1.less"

def check(cond, label):
    print(("  ok   " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)

def refused(source):
    return bool(lessc.unsafe_reason(source))

check(refused('@plugin "x.js";'), "@plugin refused")
check(refused('// @plugin "x.js";'), "@plugin in a comment refused")
check(refused('.x{width:`1+1`}'), "inline JavaScript refused")
check(refused('@import (inline) "/etc/passwd";'), "inline import refused")
check(refused('@import (less) "x";'), "less import refused")
check(refused('@import url("evil.less");'), "url(...less) import refused")
check(refused('@import "evil.less" \\.css;'), "escaped-dot media suffix refused")
check(refused('@import "evil.less"// .css\n;'), "line-comment media suffix refused")
check(refused('@x://"\n;\n@import "evil.less";'), "comment after a colon cannot hide an import")
check(refused('@x: 1//"\n;\n@import "evil.less";'), "comment after a value cannot hide an import")
check(refused('@x:red//"\n;\n@import "evil.less";'), "comment after a word cannot hide an import")
check(refused('.x{background:url(a\\") }\n@import "evil.less";'), "escaped quote in an unquoted url cannot hide an import")
check(refused('.x{background:url(a\\)b)}\n@import "evil.less";'), "escaped paren in an unquoted url cannot hide an import")
check(refused('.x{background:url(a\\\\b)}\n@import "evil.less";'), "escaped backslash in an unquoted url cannot hide an import")
check(refused('@import "evil.less" screen;'), "media suffix import refused")
check(refused('@import "x.CSS";'), "uppercase .CSS import refused")
check(refused('@import (CSS) "evil.less";'), "uppercase import option refused")
check(refused('@import (css, once) "evil.less";'), "combined import option refused")
check(refused(f'@import "{lib}";'), "palette library import refused")
check(refused('.x{background:data-uri("/etc/passwd")}'), "data-uri refused")
check(refused('.x{width:image-size("/etc/passwd")}'), "image-size refused")
check(not refused('@import (css) url("https://x/y.css");'), "css import allowed")
check(not refused('@import (css)\n  url("https://x/@{flavor}.css")\n  (prefers-color-scheme: light);'), "multi-line css import allowed")
check(not refused('@import "x.css?v=1";'), "lowercase .css import allowed")
check(not refused('@import "x.css"// note\n;'), "comment after a css import allowed")
check(not refused('.x{background:url(http://example.com//a.png)}'), "url() body is not a comment")
check(not refused('.x{background:url(a\\")}'), "escaped quote in an unquoted url allowed")
check(not refused('@import-x: 1;'), "@import-x is a variable, not an import")
raw = json.loads(bundle.read_text())
bad = [
    entry.get("name")
    for entry in raw
    if lessc.unsafe_reason(
        lessc.rewrite_imports(entry.get("sourceCode") or "", lib))
]
check(not bad, f"bundle passes guard ({len(raw)} entries)")
PY

# One explicit opt-out gives the asset checks a disabled file to inspect.
"$bin" disable claude --quiet >/dev/null 2>&1 || true

python3 - "$XDG_DATA_HOME/omaweb" "$here" <<'PY' || fail=1
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(pathlib.Path(sys.argv[2]) / "lib"))
from omaweb import config, darkreader, palette, util
from omaweb.host import Index

index = json.loads((root / "index.json").read_text())
host = Index()
host.load()

def check(cond, label):
    print(("  ok   " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)

check(index["version"] == 2, "index version")
check(index.get("omaweb") == util.VERSION, "index records the OmaWeb version")
check(index["theme"]["mode"] == "dark", "theme is dark")
check(index["counts"]["compiled"] >= 120, f"compiled {index['counts']['compiled']} styles")
check(index["counts"]["errors"] == 0, "no compile errors")
check(index["counts"]["skipped"] >= 1, f"skipped {index['counts']['skipped']} styles")
check(any(item["id"] == "stylus" for item in index["skipped"]),
      "extension-only stylus style is skipped, not an error")
check(any(s["id"] == "whatsapp-web" for s in index["styles"]),
      "WhatsApp Web gets its Catppuccin style (colors only, beside WhatsApp Slim)")
check(len(index["styles"]) >= 120, "styles in index")
check(pathlib.Path(index["cssRoot"]).is_dir(), "index points the host at the compiled css")
check(host.css("s/github/0.css").strip(), "host serves an enabled style's css")
check("s/claude/0.css" not in host.files, "host leaves a disabled style out of the index")
check(host.css("s/claude/0.css") == "", "host refuses css outside its index")
check(host.css("../../index.json") == "", "host refuses paths outside the build")

# Ports: a finished theme another plugin drops in serves as a style.
from omaweb import ports
pdir = ports.root(); pdir.mkdir(parents=True, exist_ok=True)
(pdir / "chat.css").write_text("/* ==OmaWebPort==\n@name Chat\n@match regexp https://chat\\.example/app(/.*)?$\n==/OmaWebPort== */\n.app { color: red }\n")
(pdir / "broken.css").write_text(".no { header: here }\n")
(pdir / "nomatch.css").write_text("/* ==OmaWebPort==\n@name Nothing\n==/OmaWebPort== */\n")
check([p["id"] for p in ports.load()] == ["port:chat"], "ports: only files with a header and an address load")
host = Index(); host.load()
check(host.blocks[0] == {"file": "port:chat", "matches": [{"type": "regexp", "value": "https://chat\\.example/app(/.*)?$"}], "port": True},
      "ports: served first, as a style block")
check(".app { color: red }" in host.css("port:chat"), "ports: the host serves the port's css")
check(host.css("port:broken") == "", "ports: a file without a header isn't served")
before = host.gen
import os, time
st = (pdir / "chat.css").stat(); os.utime(pdir / "chat.css", (st.st_atime, st.st_mtime + 5))
check(host.stamp() != host.mtime, "ports: a rebuilt port makes the host reload")
cfg_path = util.config_path(); saved = cfg_path.read_text()
cfg = json.loads(saved); cfg.setdefault("overrides", {})["port:chat"] = False; cfg_path.write_text(json.dumps(cfg))
host = Index(); host.load()
check("port:chat" not in host.files, "ports: off like any style")
cfg_path.write_text(saved)
for f in pdir.glob("*.css"):
    f.unlink()
host = Index(); host.load()

check(config.normalize({"probe": {"urls": {}}, "extraSites": []})
      == {"version": 1, "theme": "auto", "overrides": {}, "addresses": {},
          "engines": {"styles": True, "reader": "auto", "fixes": True, "remap": "auto",
                      "modes": "theme", "paused": False},
          "darkreader": {"unthemed": []}},
      "config drops probe and extra sites")
check(config.normalize({"engines": {"styles": "off", "reader": "on"}})["engines"]
      == {"styles": False, "reader": True, "fixes": True, "remap": "auto",
         "modes": "theme", "paused": False}, "config: engine switches")
check(config.normalize({"engines": {"remap": "off"}})["engines"]["remap"] is False, "config: remap switch")

# Reader engine, offline: a stand-in darkreader.js and a tiny fixes list.
from omaweb import reader
check(not reader.available() and not reader.engines()["reader"],
      "reader: off until Dark Reader's engine is fetched")
rdir = reader.root()
rdir.mkdir(parents=True, exist_ok=True)
(rdir / "darkreader.js").write_text("/* stand-in */\n")
reader.fixes_path().write_text(
    "*\n\nINVERT\n.logo\n\nCSS\n::placeholder { opacity: .5 }\n\n"
    "================================\n\nexample.com\n\nINVERT\n.chart\n\n"
    "IGNORE INLINE STYLE\n.swatch\n\n"
    "================================\n\nexample.com/docs\n\nCSS\n.toc { color: red }\n")
fixes = reader.parse_fixes(reader.fixes_path().read_text())
check([f["url"] for f in fixes] == [["*"], ["example.com"], ["example.com/docs"]],
      "reader: fixes parse into blocks")
fix = reader.fix_for("https://www.example.com/docs/a", fixes)
check(fix["invert"] == [".logo"] and ".toc" in fix["css"] and "placeholder" in fix["css"],
      "reader: generic fix plus the most specific site fix")
check(reader.fix_for("https://other.test/", fixes)["invert"] == [".logo"],
      "reader: other sites get the generic fix")
for url, pattern, want in [
    ("https://www.example.com/a", "example.com", True),
    ("https://sub.example.com/", "example.com", False),
    ("https://sub.example.com/", "*.example.com", True),
    ("https://example.com/docs/x", "example.com/docs", True),
    ("https://example.com/doc", "example.com/docs", False),
    ("https://example.com/x", "/example\\.com/x/", True),
]:
    check(reader.url_matches(url, pattern) is want, f"reader: {pattern} vs {url}")
sample = ("x;\n    function _modifyBackgroundColor(rgb, theme) {\n        return 1;\n    }\n"
          "    function _modifyForegroundColor(rgb, theme) {\n        return 2;\n    }\n"
          "    function _modifyBorderColor(rgb, theme) {\n        return 3;\n    }\n")
patched, ok = reader.patch_script(sample)
check(ok and patched.count("__omawebSnap(") == 4 and "function __omawebHSL" in patched,
      "reader: accent patch wraps the three color functions")
check(reader.patch_script("no anchors here") == ("no anchors here", False),
      "reader: accent patch leaves a changed engine alone")
ld, ok = reader.patch_script(sample + "        const m = c.match(\n            " + reader.LIGHT_DARK[0] + "\n        );\n")
check(ok and reader.LIGHT_DARK[1] in ld and reader.LIGHT_DARK[0] not in ld,
      "reader: light-dark() takes hex colors")
check(reader.patch_script(sample)[1], "reader: the accent patch applies without the light-dark() line")
# Gradient text and colors beside a variable: hooks into Dark Reader's own
# lines, each optional, and the helpers they call, run for real under node.
plain = reader.patch_script(sample)[0]
check("__omawebTextClip" not in plain and "__omawebBgLiterals" not in plain,
      "reader: no gradient or literal hooks on an engine without their lines")
ink, ok = reader.patch_script(sample + reader.INK_GUARD + "\n" + reader.INK_ANCHOR + "\n")
check(ok and reader.INK_HOOK in ink and ink.count("function __omawebTextClip(") == 1,
      "reader: a gradient clipped to text converts as text")
check(reader.INK_HOOK not in reader.patch_script(sample + reader.INK_ANCHOR + "\n")[0],
      "reader: the gradient hook stays off when gradient colors changed upstream")
lit, ok = reader.patch_script(sample + reader.LITERAL_ANCHOR + "\n" + reader.LITERAL_FIRST[0] + "\n")
check(ok and 'if (property !== "box-shadow") {' in lit and "__omawebBgLiterals(variableReplaced, theme, rule)" in lit
      and reader.LITERAL_FIRST[1] in lit
      and lit.count("function __omawebBgLiterals(") == 1,
      "reader: colors beside a variable in a background are converted")
check(reader.LITERAL_FIRST[1] not in reader.patch_script(sample + reader.LITERAL_FIRST[0] + "\n")[0],
      "reader: the rgb()-first hook needs the literal hook")
import json as _json
check(_json.load(open("manifest.json"))["version"] == util.VERSION,
      "util.VERSION matches manifest.json")
svgp, ok = reader.patch_script(sample + reader.SVG_ANCHOR + "\n")
check(ok and svgp.count("const __omawebView") == 1 and "+ __omawebView}" in svgp,
      "reader: SVG sprite views (url#view) keep their fragment")
import shutil, subprocess
if shutil.which("node"):
    hook = subprocess.run(["node", "tests/canvas-hook.mjs", "extension/background.js"],
                          capture_output=True, text=True)
    check(hook.returncode == 0, "canvas hook: paper on base, ink on text, colors by role ("
          + str(hook.stdout.count("ok  ")) + " checks)")
    again = subprocess.run(["node", "tests/reader-repeat.mjs", "extension/background.js"],
                           capture_output=True, text=True)
    check(again.returncode == 0, "reader: the same theme and fix again leaves it as is ("
          + str(again.stdout.count("ok  ")) + " checks)")
    limits = subprocess.run(["node", "tests/fetch-limits.mjs", "extension/background.js"],
                            capture_output=True, text=True)
    check(limits.returncode == 0, "downloads for recoloring: capped in size, time and number ("
          + str(limits.stdout.count("ok  ")) + " checks)")
    styled = subprocess.run(["node", "tests/style-check.mjs"], capture_output=True, text=True)
    check(styled.returncode == 0, "style check: a white page is on the theme only when the theme's base is white")
    probe = r"""
const tryModifyBgColor = (c) => "BG<" + c + ">", tryModifyTextColor = (c) => "TX<" + c + ">";
const parseColorWithCache = (c) => {
  c = c.trim().toLowerCase();
  if (c === "transparent" || /,\s*0\)$/.test(c)) return {r: 0, g: 0, b: 0, a: 0};
  return /^#[0-9a-f]{3,8}$/.test(c) || /^(rgba?|hsla?)\([^()]*\)$/.test(c) || ["white", "black"].includes(c) ? {r: 1, g: 1, b: 1, a: 1} : null;
};
""" + reader.INK_HELPER + r"""
const rule = (clip, prefixed = "") => ({style: {getPropertyValue: (p) => p === "background-clip" ? clip : p === "-webkit-background-clip" ? prefixed : ""}});
const cases = [
  ["#f6f8f0 var(--darkreader-bgimg--x, none) center/cover no-repeat", null, "BG<#f6f8f0> var(--darkreader-bgimg--x, none) center/cover no-repeat"],
  ["var(--x) no-repeat center white", null, "var(--x) no-repeat center BG<white>"],
  ["var(--a, #fff) no-repeat", null, "var(--a, #fff) no-repeat"],
  ["url(\"a) b.png\") #fff var(--pos)", null, "url(\"a) b.png\") BG<#fff> var(--pos)"],
  ["linear-gradient(to right, #fff 0%, rgba(0, 0, 0, 0.5) 100%), var(--x)", null, "linear-gradient(to right, BG<#fff> 0%, BG<rgba(0, 0, 0, 0.5)> 100%), var(--x)"],
  ["linear-gradient(var(--a), #eee)", null, "linear-gradient(var(--a), BG<#eee>)"],
  ["transparent var(--x)", null, "transparent var(--x)"],
  ["rgba(0, 0, 0, 0) var(--x)", null, "rgba(0, 0, 0, 0) var(--x)"],
  ["rgb(var(--rgb)) var(--x) cover", null, "rgb(var(--rgb)) var(--x) cover"],
  ["linear-gradient(#000, #333) var(--p)", rule("text"), "linear-gradient(TX<#000>, TX<#333>) var(--p)"],
  ["#000 var(--p)", rule("", "text"), "TX<#000> var(--p)"],
  ["#000 var(--p)", rule("border-box"), "BG<#000> var(--p)"],
];
const bad = cases.filter(([value, r, want]) => __omawebBgLiterals(value, {}, r) !== want).map(([value, r]) => value + " => " + __omawebBgLiterals(value, {}, r));
if (__omawebTextClip(null) || __omawebTextClip({}) || !__omawebTextClip(rule("border-box, text"))) bad.push("text clip");
if (__omawebPieces("rgb(1, 2, 3)").length !== 1 || __omawebPieces("rgb(1, 2, 3) var(--x)").length !== 3) bad.push("pieces");
console.log(bad.length ? "BAD " + bad.join(" ;; ") : "ok");
"""
    ran = subprocess.run(["node", "-e", probe], capture_output=True, text=True)
    check(ran.stdout.strip() == "ok", "reader: the background helpers leave variables, pictures and clear colors alone"
          + ("" if ran.stdout.strip() == "ok" else f" ({(ran.stdout + ran.stderr).strip()[:300]})"))
    mirror = r"""
""" + reader.PATCH_HELPER + r"""
const roles = {text: "#4c4f69", subtext1: "#5c5f77", subtext0: "#6c6f85", overlay2: "#7c7f93", overlay1: "#8c8fa1",
  overlay0: "#9ca0b0", surface2: "#acb0be", surface1: "#bcc0cc", surface0: "#ccd0da", base: "#eff1f5", mantle: "#e6e9ef", crust: "#dce0e8"};
const dark = {mode: 0, omawebDarkPage: true, omawebRoles: roles};
const plain = {mode: 0, omawebRoles: roles};
const rgb = (h) => ({r: parseInt(h.slice(1, 3), 16), g: parseInt(h.slice(3, 5), 16), b: parseInt(h.slice(5, 7), 16)});
const bad = [];
const want = (label, got, exp) => { if (got !== exp) bad.push(label + ": " + got); };
want("black page", __omawebSnap("background", rgb("#000000"), dark, "#4c4f69"), "#eff1f5");
want("white words", __omawebSnap("text", rgb("#ffffff"), dark, "#eff1f5"), "#4c4f69");
want("light gray words", __omawebSnap("text", rgb("#aaaaaa"), dark, "#9ca0b0"), "#7c7f93");
want("dark panel", __omawebSnap("background", rgb("#222222"), dark, "#5c5f77"), "#dce0e8");
want("a color keeps its role", __omawebSnap("text", rgb("#ff8800"), dark, "#ff8800").toLowerCase() === "#ff8800", false);
want("not a dark page", __omawebSnap("text", rgb("#aaaaaa"), plain, "#9ca0b0"), "#9ca0b0");
want("dark theme", __omawebSnap("text", rgb("#aaaaaa"), {...dark, mode: 1}, "#9ca0b0") === "#7c7f93", false);
console.log(bad.length ? "BAD " + bad.join(" ;; ") : "ok");
"""
    ran = subprocess.run(["node", "-e", mirror], capture_output=True, text=True)
    check(ran.stdout.strip() == "ok", "reader: a page that was dark has its grays mirrored on a light theme"
          + ("" if ran.stdout.strip() == "ok" else f" ({(ran.stdout + ran.stderr).strip()[:300]})"))
    fill = r"""
const parseColorWithCache = (c) => {
  const m = c.match(/^#([0-9a-f]{6})$/i); if (!m) return null;
  const n = parseInt(m[1], 16); return {r: n >> 16 & 255, g: n >> 8 & 255, b: n & 255, a: 1};
};
""" + reader.PATCH_HELPER + reader.FILL_HELPER + r"""
const theme = {omawebRoles: {mauve: "#cba6f7", green: "#a6e3a1", red: "#f38ba8", base: "#1e1e2e"}};
const rule = (sel, bg = "") => ({selectorText: sel, style: {getPropertyValue: (p) => p === "background-color" ? bg : ""}});
const bad = [];
const want = (label, got, exp) => { if (got !== exp) bad.push(label + ": " + got); };
want("button class", __omawebIsButton(rule(".button_F7qvhY")), true);
want("primary class", __omawebIsButton(rule(".primary_F7qvhY")), true);
want("btn in a list", __omawebIsButton(rule("nav a, .btn-primary:hover")), true);
want("camelCase button", __omawebIsButton(rule(".tryDiscordButton-Lr79aI")), true);
want("cta word", __omawebIsButton(rule(".hero-cta")), true);
want("contact is no cta", __omawebIsButton(rule(".contact")), false);
want("button ancestor only", __omawebIsButton(rule(".button-row .label")), false);
want("primary-ish word", __omawebIsButton(rule(".primaryNav")), false);
want("no selector", __omawebIsButton({}), false);
want("blurple fill", __omawebFillValue("#5865f2", theme), "#cba6f7");
want("green fill", __omawebFillValue("#23a55a", theme), "#a6e3a1");
want("gray no fill", __omawebFillValue("#4e5058", theme), null);
want("pale tint no fill", __omawebFillValue("#e8f0fe", theme), null);
want("var bg", __omawebFillVar("var(--brand)", rule(".button"), "N"), "var(--darkreader-omaweb-fill--brand, N)");
want("var bg not a button", __omawebFillVar("var(--brand)", rule(".card"), "N"), "N");
want("text on var fill", __omawebOnFill(rule(".primary", "var(--bg)"), theme, "N"), "var(--darkreader-omaweb-onfill--bg, N)");
want("text on color fill", __omawebOnFill(rule(".btn", "#5865f2"), theme, "N"), "#1e1e2e");
want("text on gray", __omawebOnFill(rule(".btn", "#4e5058"), theme, "N"), "var(--darkreader-omaweb-onfill-self, N)");
const self = (r) => { const d = []; __omawebOnFillSelf(r, theme, d); return d.map((e) => e.property + "=" + e.value(theme).declarations[0].value).join(" "); };
want("fill marks the element", self(rule(".primary_vX6Hs", "#0cac0d")), "--darkreader-omaweb-onfill-self=#1e1e2e");
want("other solid bg clears the mark", self(rule(".menu", "#ffffff")), "--darkreader-omaweb-onfill-self=initial");
want("gray button clears the mark", self(rule(".btn", "#4e5058")), "--darkreader-omaweb-onfill-self=initial");
want("see-through bg leaves the mark", self(rule(".btn", "")), "");
want("var fill marks with its twin", self(rule(".btn", "var(--x)")), "--darkreader-omaweb-onfill-self=var(--darkreader-omaweb-onfill--x)");
want("var bg not a button leaves the mark", self(rule(".menu", "var(--x)")), "");
want("mixed var bg leaves the mark", self(rule(".btn", "linear-gradient(var(--x), var(--y))")), "");
const decl = (v) => { const d = []; __omawebFillTwins("--x", v, theme, d); return d.map((e) => e.property + "=" + e.value).join(" "); };
want("twins of a color", decl("#5865f2"), "--darkreader-omaweb-fill--x=#cba6f7 --darkreader-omaweb-onfill--x=#1e1e2e");
want("twins follow a variable", decl("var(--brand-500)"), "--darkreader-omaweb-fill--x=var(--darkreader-omaweb-fill--brand-500) --darkreader-omaweb-onfill--x=var(--darkreader-omaweb-onfill--brand-500)");
want("no twins for gray", decl("#2b2d31"), "");
console.log(bad.length ? "BAD " + bad.join(" ;; ") : "ok");
"""
    ran = subprocess.run(["node", "-e", fill], capture_output=True, text=True)
    check(ran.stdout.strip() == "ok", "reader: filled buttons take the role for their hue, with base text"
          + ("" if ran.stdout.strip() == "ok" else f" ({(ran.stdout + ran.stderr).strip()[:300]})"))
filled, ok = reader.patch_script(sample + "".join(anchor + "\n" for anchor, _ in reader.FILL_HOOKS.values()))
check(ok and all(hook in filled for _, hook in reader.FILL_HOOKS.values()) and filled.count("function __omawebFillTwins(") == 1,
      "reader: the button fill hooks apply where their anchors are")
check("__omawebFillTwins" not in reader.patch_script(sample)[0], "reader: no fill helpers without the anchors")
if shutil.which("node"):
    hslp = r"""
const parseColorWithCache = (c) => {
  const m = c.match(/^hsl\((\S+) (\S+)% (\S+)%\)$/); if (!m) return c === "#101019" ? {r: 16, g: 16, b: 25, a: 1} : null;
  const h = +m[1], s = m[2] / 100, l = m[3] / 100, k = (n) => (n + h / 30) % 12, a = s * Math.min(l, 1 - l);
  const f = (n) => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)))));
  return {r: f(0), g: f(8), b: f(4), a: 1};
};
""" + reader.PATCH_HELPER + reader.HSL_PARTS_HELPER + r"""
const bad = [];
const black = __omawebHslIn("0 0% 0%");
if (!black || black.r !== 0 || black.g !== 0) bad.push("parts in");
if (__omawebHslIn("16, 16, 25") !== null || __omawebHslIn("var(--x)") !== null) bad.push("rgb parts stay Dark Reader's");
if (__omawebHslOut({r: 16, g: 16, b: 25}) !== "240 22% 8%") bad.push("parts out: " + __omawebHslOut({r: 16, g: 16, b: 25}));
console.log(bad.length ? "BAD " + bad.join(" ;; ") : "ok");
"""
    ran = subprocess.run(["node", "-e", hslp], capture_output=True, text=True)
    check(ran.stdout.strip() == "ok", "reader: bare HSL parts convert as HSL and stay HSL parts"
          + ("" if ran.stdout.strip() == "ok" else f" ({(ran.stdout + ran.stderr).strip()[:300]})"))
hp, ok = reader.patch_script(sample + reader.HSL_PARTS[0] + "\n")
check(ok and reader.HSL_PARTS[1] in hp and hp.count("function __omawebHslIn(") == 1, "reader: the HSL parts hook applies where its anchor is")
bp, ok = reader.patch_script(sample + "        " + reader.BODY_UNDER[0] + "\n")
check(ok and reader.BODY_UNDER[1] in bp and reader.BODY_UNDER[0] not in bp, "reader: the page color goes on the root only, not over what sits behind the body")
from omaweb import fixes as fixmod
twin = fixmod.opposite({"base": "#1e1e2e", "text": "#cdd6f4", "crust": "#11111b", "blue": "#89b4fa"})
check(twin["base"] > "#d" and twin["text"] < "#4" and twin["crust"] < twin["base"],
      "fixes: the made-up light twin of a dark theme")
css = fixmod.roles_css({"base": "#1e1e2e", "text": "#cdd6f4"}, "dark")
check("--omaweb-dark-base:#1e1e2e" in css and "--omaweb-light-base:#" in css and "--omaweb-base:#1e1e2e" in css,
      "fixes: roles per mode, the theme's own and its twin")
check("--omaweb-light-base:#1e1e2e" in fixmod.roles_css({"base": "#1e1e2e", "text": "#cdd6f4"}, "dark", False),
      "fixes: with the theme winning, both modes are the theme")

# Icon filters: Catppuccin's own chains are the reference for the color math,
# and a theme's chains must paint the theme's colors.
from omaweb import filters
lib = pathlib.Path(sys.argv[2]) / "lib" / "vendor" / "less" / "lib" / "std" / "v1.less"
own = filters.stock(lib)
def off(chain, color):
    got = filters.rendered(chain)
    return sum(abs(int(got[i:i + 2], 16) - int(color[i:i + 2], 16)) for i in (1, 3, 5))
check(len(own) == 4 and all(len(flavor) == 26 for flavor in own.values()),
      "filters: Catppuccin's chains read from its library")
check(max(off(chain, color) for flavor in own.values() for color, chain in flavor.values()) <= 20,
      "filters: Catppuccin's chains paint Catppuccin's colors (the color math matches)")
check(filters.for_roles({r: c for r, (c, _) in own["mocha"].items()}, "dark", lib)
      == {r: chain for r, (_, chain) in own["mocha"].items()},
      "filters: a stock color keeps Catppuccin's stock chain")
check(filters.for_roles({"text": "#cdd6f4"}, "dark", lib) == {}, "filters: none unless every role has a color")
chains = index["theme"]["filters"]
check(set(chains) == set(palette.ROLE_NAMES), "filters: the index has a chain per role")
check(max(off(chains[r], index["theme"]["roles"][r]) for r in chains) <= 20,
      "filters: each chain paints its role's color")
check(filters.css(filters.solve("#7aa2f7")[0]) == filters.css(filters.solve("#7aa2f7")[0]),
      "filters: the same color always gives the same chain")
gmail = (pathlib.Path(index["cssRoot"]) / "s" / "gmail" / "0.css").read_text()
check(chains["text"] in gmail and own["mocha"]["text"][1] not in gmail,
      "filters: a compiled style carries the theme's chains, not Catppuccin's")
css = fixmod.roles_css(index["theme"]["roles"], "dark", True, chains)
check("--omaweb-text-filter:" + chains["text"] in css and "--omaweb-accent-filter:" + chains["mauve"] in css,
      "fixes: each role's icon filter as a variable")
check("--omaweb-crust-filter:" in host.message()["rolesCss"], "host: the filters ride with the roles")
half = reader.patch_script(sample + "const schemeColor = isSystemDarkModeEnabled()\n    ? match[3]\n    : match[1];\n")[0]
check("const schemeColor = match[1];" in half, "reader: light-dark() takes the light half")
check(set(reader.theme(index)["omawebRoles"]) == set(reader.SNAP_ROLES),
      "reader: theme carries the Catppuccin roles")
config.set_unthemed("skipme.test", True)
host = Index(); host.load()
check(host.engines["reader"], "reader: auto turns on without the Dark Reader extension")
check(host.message()["readerTheme"]["darkSchemeBackgroundColor"]
      == index["theme"]["roles"]["base"], "reader: theme follows colors.toml")
check(host.reader_for("https://example.com/")["paint"], "reader: paints an uncovered site")
check(not host.reader_for("https://skipme.test/")["paint"], "reader: skips an unthemed site")
config.set_engine("styles", False)
host = Index(); host.load()
check(host.message()["blocks"] == [] and not host.files, "engine: styles off sends no styles")
config.set_engine("styles", True)
config.set_engine("reader", False)
host = Index(); host.load()
check(not host.reader_for("https://example.com/")["paint"], "engine: reader off paints nothing")
check(not host.reader_for("https://example.com/")["remap"], "remap: auto leaves unpicked sites to the reader")
config.set_engine("remap", True)
host = Index(); host.load()
check(host.reader_for("https://example.com/")["remap"], "remap: on, still allowed with the reader off")
check(not host.reader_for("https://skipme.test/")["remap"], "remap: skips an unthemed site")
check(host.message()["engines"]["remap"] and "--omaweb-base:" in host.message()["rolesCss"],
      "remap: on by default, with the theme's role variables")
config.set_engine("remap", False)
host = Index(); host.load()
check(not host.reader_for("https://example.com/")["remap"] and not host.message()["engines"]["remap"],
      "engine: remap off")
config.set_engine("remap", "auto")
config.set_engine("reader", "auto")
config.set_unthemed("skipme.test", False)

# Fixes: the security baseline, installing, and how the host serves them.
from omaweb import fixes
good = ("/* ==OmaWebFix==\n@name GitHub tweak\n@match domain github.com\n@engine styles\n"
        "==/OmaWebFix== */\n.Header { background: var(--omaweb-mantle) !important; }\n")
reader_fix = ("/* ==OmaWebFix==\n@name Example\n@match domain example.com\n@engine reader\n"
              "==/OmaWebFix== */\na { color: var(--omaweb-accent) !important; }\n")
check(fixes.problems(good) == [], "fixes: a plain recoloring fix passes")
for bad_css, label in [
    (".x{background:url(https://evil.test/p.gif)}", "url()"),
    ("@import 'https://evil.test/a.css';", "@import"),
    (".x{background:u\\72l(x)}", "escape"),
    (".x{behavior:url(x.htc)}", "behavior"),
    ("@font-face{font-family:x}", "@font-face"),
]:
    check(fixes.problems(good + bad_css), f"fixes: refuses {label}")
check("missing the ==OmaWebFix== header" in fixes.problems(".x{}"), "fixes: header required")
outcome = fixes.install({"github": good, "example": reader_fix,
                         "evil": good + ".x{background:url(https://evil.test/)}"})
check(outcome["kept"] == ["example", "github"] and "evil" in outcome["refused"],
      "fixes: install keeps good fixes and refuses bad ones")
check(fixes.matches("https://gist.github.com/x", [{"type": "domain", "value": "github.com"}]),
      "fixes: domain match covers subdomains, as Stylus does")
host = Index(); host.load()
check(any(b.get("fix") and b["file"] == "fix:github" for b in host.blocks),
      "fixes: a styles fix joins the index after the styles")
check(host.blocks[-1].get("fix"), "fixes: fixes come last")
served = host.css("fix:github")
check(served.startswith(":root{") and "--omaweb-accent:" in served and ".Header" in served,
      "fixes: served with the theme's role variables")
check(host.css("fix:evil") == "", "fixes: a refused fix is never served")
answer = host.reader_for("https://example.com/")
check("var(--omaweb-accent)" in answer["fix"]["css"] and "--omaweb-base:" in answer["fix"]["css"],
      "fixes: a reader fix rides along with Dark Reader's fix")
config.set_engine("remap", True)
host = Index(); host.load()
check(".Header" in host.reader_for("https://github.com/x")["remapCss"]
      and "var(--omaweb-accent)" not in host.reader_for("https://example.com/")["remapCss"],
      "fixes: a styles fix also rides with the remap; a reader fix doesn't")
check(fixes.problems(good.replace("@engine styles", "@engine styles\n@remap maybe")), "fixes: refuses a bad @remap")
fixes.install({"github": good, "example": reader_fix.replace("@engine reader", "@engine reader\n@remap off")})
host = Index(); host.load()
check(not host.reader_for("https://example.com/")["remap"] and host.reader_for("https://github.com/")["remap"],
      "fixes: @remap off hands a site to the reader")
fixes.install({"github": good, "example": reader_fix.replace("@engine reader", "@engine any\n@reader off\n@styles off")})
host = Index(); host.load()
check(not host.reader_for("https://example.com/")["paint"] and not host.reader_for("https://example.com/")["remap"]
      and host.reader_for("https://github.com/")["remap"],
      "fixes: @reader off keeps the reader and the remap off its site, and only there")
config.set_engine("remap", "auto")
fixes.install({"github": good.replace("@engine styles", "@engine styles\n@remap on")})
host = Index(); host.load()
check(host.reader_for("https://github.com/")["remap"] and not host.reader_for("https://example.com/")["remap"],
      "fixes: on auto, @remap on picks the sites the remap paints")
check(fixes.problems(good.replace("@engine styles", "@engine styles\n@styles maybe")), "fixes: refuses a bad @styles")
fixes.install({"skip": reader_fix.replace("@engine reader", "@engine reader\n@styles off")})
host = Index(); host.load()
check(host.message()["styleSkip"] == [[{"type": "domain", "value": "example.com"}]],
      "fixes: @styles off reaches the extension")
check(fixes.problems(reader_fix.replace("@engine reader", "@engine reader\n@reader maybe")), "fixes: refuses a bad @reader")
fixes.install({"hand": reader_fix.replace("@engine reader", "@engine reader\n@reader on")})
host = Index(); host.load()
check(host.engines["reader"] and host.message()["styleSkip"] == [[{"type": "domain", "value": "example.com"}]],
      "fixes: @reader on hands a styled site to the reader")
config.set_engine("reader", False)
host = Index(); host.load()
check(host.message()["styleSkip"] == [], "fixes: with the reader off, @reader on leaves the style on")
config.set_engine("reader", "auto")
check(fixes.problems(reader_fix.replace("@engine reader", "@engine reader\n@canvas off")), "fixes: refuses a bad @canvas")
fixes.install({"docs": reader_fix.replace("example.com", "docs.google.com").replace("@engine reader", "@engine reader\n@canvas on")})
host = Index(); host.load()
docs = host.reader_for("https://docs.google.com/document/d/x/edit")
check(docs["canvas"] and not host.reader_for("https://example.com/")["canvas"],
      "fixes: @canvas on reaches the extension for its pages only")
check(not any("canvas" in s.lower() for s in (docs.get("fix") or {}).get("invert") or []),
      "fixes: with @canvas on, Dark Reader's own canvas inversion is dropped")
from omaweb.host import OVERLAY_STYLES
check("shinigami-eyes" in OVERLAY_STYLES, "host: add-on styles are overlays")
config.set_engine("fixes", False)
host = Index(); host.load()
check(not any(b.get("fix") for b in host.blocks), "engine: fixes off drops them")
config.set_engine("fixes", True)
fixes.install({})
host = Index(); host.load()
cfg_norm = config.normalize(
    {"darkreader": {"unthemed": [" a.test ", "a.test", "b.test", 3]}})
check(cfg_norm["darkreader"]["unthemed"] == ["a.test", "b.test"],
      "config: unthemed list is cleaned")
check(config.is_enabled({}, "chatgpt"), "config: styles are on by default")
check(not config.is_enabled({"overrides": {"chatgpt": False}}, "chatgpt"),
      "config: an explicit override still opts out")

check(darkreader.site_patterns([{"type": "domain", "value": "*.example.com"}])
      == ["example.com"], "darkreader: domain wildcard becomes a host")
check(darkreader.site_patterns([{"type": "prefix", "value": "https://go.dev/tour/"}])
      == ["go.dev/tour"], "darkreader: prefix keeps its path")
check(darkreader.site_patterns([{"type": "regexp", "value": r"^https?://example\..*"}])
      == [r"/^https?://example\..*/"], "darkreader: regexp is wrapped")
check(darkreader.normalize_pattern("https://example.com/path/") == "example.com/path",
      "darkreader: URL normalizes to host/path")
check(darkreader.normalize_pattern(r"/^https?://example\./") == r"/^https?://example\./",
      "darkreader: regexp pattern is preserved")

PY

note "no Dark Reader settings file"
fakehome="$tmp/home"
mkdir -p "$fakehome/Downloads"
drdir="$XDG_CONFIG_HOME/google-chrome/Default/Extensions/eimadpbcbfnmbkopoojfekhnkhdbieeh"
mkdir -p "$drdir"
HOME=$fakehome "$bin" sync >/dev/null 2>&1
if [[ ! -e $fakehome/Downloads/omaweb-darkreader.json && ! -e $XDG_DATA_HOME/omaweb/darkreader.json ]]; then
  ok "a theme switch writes no Dark Reader settings, even with Dark Reader installed"
else
  bad "a theme switch still writes Dark Reader settings"
fi
if ! "$bin" darkreader export >/dev/null 2>&1 && ! "$bin" darkreader copy-to >/dev/null 2>&1; then
  ok "darkreader export and copy-to are gone"
else
  bad "darkreader export or copy-to still answer"
fi
rm -rf "$drdir" "$fakehome"

note "dark reader site handoff"
if "$bin" darkreader take github.com --json \
    >"$tmp/dr-take.json"; then
  ok "darkreader take"
else
  bad "darkreader take"
fi
python3 - "$tmp/dr-take.json" "$XDG_CONFIG_HOME/omaweb/config.json" <<'PY' || fail=1
import json, sys
take = json.load(open(sys.argv[1]))
cfg = json.load(open(sys.argv[2]))
assert "github" in take["disabledStyles"], take
assert cfg["overrides"]["github"] is False, cfg
assert take["unthemed"] == [], take
PY
mkdir -p "$drdir"
off=$("$bin" darkreader take github.com 2>&1 || true)
rm -rf "$drdir"
on=$("$bin" darkreader take github.com 2>&1 || true)
if [[ $off == *"reader is off (the Dark Reader extension is installed)"* && $off == *"omaweb darkreader restore github.com"* \
      && $off != *"now paints"* && $on == *"now paints github.com"* ]]; then
  ok "darkreader take says when the reader is off"
else
  bad "darkreader take claims a reader that is off"
  printf '%s\n--\n%s\n' "$off" "$on"
fi
if "$bin" match --all https://github.com | grep -q 'github.*(disabled)'; then
  ok "match --all finds the disabled style"
else
  bad "match --all missed the disabled style"
fi
if "$bin" darkreader restore github.com --json \
    >"$tmp/dr-restore.json"; then
  ok "darkreader restore"
else
  bad "darkreader restore"
fi
python3 - "$tmp/dr-restore.json" "$XDG_CONFIG_HOME/omaweb/config.json" <<'PY' || fail=1
import json, sys
restored = json.load(open(sys.argv[1]))
cfg = json.load(open(sys.argv[2]))
assert "github" in restored["restoredStyles"], restored
assert cfg["overrides"]["github"] is True, cfg
PY
if "$bin" match https://github.com | grep -q '^github'; then
  ok "restored style matches again"
else
  bad "restored style still missing"
fi
if "$bin" darkreader unthemed unthemed.test --json \
    >"$tmp/dr-unthemed.json"; then
  ok "darkreader unthemed"
else
  bad "darkreader unthemed"
fi
python3 - "$tmp/dr-unthemed.json" "$XDG_CONFIG_HOME/omaweb/config.json" <<'PY' || fail=1
import json, sys
unthemed = json.load(open(sys.argv[1]))
cfg = json.load(open(sys.argv[2]))
assert unthemed["unthemed"] == ["unthemed.test"], unthemed
assert cfg["darkreader"]["unthemed"] == ["unthemed.test"], cfg
PY
if "$bin" darkreader list --json | python3 -c '
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d["unthemed"] == ["unthemed.test"] else 1)
'; then
  ok "darkreader list"
else
  bad "darkreader list"
fi
if "$bin" darkreader unthemed unthemed.test --remove --json \
    >"$tmp/dr-theme-again.json"; then
  ok "darkreader unthemed --remove"
else
  bad "darkreader unthemed --remove"
fi
python3 - "$tmp/dr-theme-again.json" "$XDG_CONFIG_HOME/omaweb/config.json" <<'PY' || fail=1
import json, sys
removed = json.load(open(sys.argv[1]))
cfg = json.load(open(sys.argv[2]))
assert removed["removed"] is True, removed
assert cfg["darkreader"]["unthemed"] == [], cfg
PY

note "reset exclusions"
"$bin" darkreader take github.com --json >/dev/null
"$bin" darkreader unthemed unthemed.test --json \
  >/dev/null
if "$bin" reset --dry-run --json | python3 -c '
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d.get("dryRun") and d["clearedOverrides"].get("github") is False
         and d["clearedUnthemed"] == ["unthemed.test"] else 1)
'; then
  ok "reset --dry-run"
else
  bad "reset --dry-run"
fi
if "$bin" reset --yes --json >"$tmp/reset.json"; then
  ok "reset"
else
  bad "reset"
fi
python3 - "$tmp/reset.json" "$XDG_CONFIG_HOME/omaweb/config.json" <<'PY' || fail=1
import json, sys
cleared = json.load(open(sys.argv[1]))
cfg = json.load(open(sys.argv[2]))
assert cleared["clearedOverrides"].get("github") is False, cleared
assert cfg["overrides"] == {}, cfg
assert cfg["darkreader"]["unthemed"] == [], cfg
PY
if "$bin" match https://github.com | grep -q '^github'; then
  ok "reset re-enabled the style"
else
  bad "reset left the style disabled"
fi

if "$bin" status --json >"$tmp/status.json"; then
  if python3 - "$tmp/status.json" <<'PY'; then
import json, sys
d = json.load(open(sys.argv[1]))
sys.exit(0 if d["darkreader"]["unthemed"] == [] and "browsers" in d["extension"] else 1)
PY
    ok "status --json"
  else
    bad "status --json payload"
  fi
else
  bad "status --json"
fi

note "live enable/disable"
if "$bin" enable twitter --quiet; then ok "enable"; else bad "enable"; fi
if served twitter; then ok "enabled style now has css"; else bad "enable did not rewrite the file"; fi
"$bin" disable twitter --quiet || true
if ! served twitter; then ok "disable empties the file"; else bad "disable did not empty the file"; fi
cp "$XDG_CONFIG_HOME/omaweb/config.json" "$tmp/config-before-all.json"
if "$bin" enable --all --quiet; then ok "enable --all"; else bad "enable --all"; fi
if served chatgpt; then
  ok "enable --all includes a login-walled style"
else
  bad "enable --all missed a login-walled style"
fi
if "$bin" disable --all --quiet; then ok "disable --all"; else bad "disable --all"; fi
if ! served chatgpt; then
  ok "disable --all empties login-walled styles"
else
  bad "disable --all left a login-walled style painted"
fi
cp "$tmp/config-before-all.json" "$XDG_CONFIG_HOME/omaweb/config.json"
"$bin" apply --no-fetch --quiet >/dev/null 2>&1 || true

note "native host protocol"
python3 - "$here" "$XDG_DATA_HOME/omaweb/index.json" <<'PY' || fail=1
import json, os, struct, subprocess, sys, time
here, index_path = sys.argv[1], sys.argv[2]

def check(cond, label):
    print(("  ok   " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)

def read(proc):
    head = proc.stdout.read(4)
    return json.loads(proc.stdout.read(struct.unpack("=I", head)[0]))

def write(proc, msg):
    data = json.dumps(msg).encode()
    proc.stdin.write(struct.pack("=I", len(data)) + data)
    proc.stdin.flush()

proc = subprocess.Popen([sys.executable, os.path.join(here, "bin", "omaweb-host")],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
try:
    first = read(proc)
    check(first["type"] == "index" and first["blocks"], "host opens with the style index")
    write(proc, {"type": "css", "id": 7, "file": "s/wikipedia/0.css"})
    parts = []
    while True:
        msg = read(proc)
        check(msg["type"] == "css" and msg["id"] == 7, "css answer carries the request id")
        parts.append(msg["css"])
        if msg["last"]:
            break
    check(len("".join(parts)) > 100000 and len(parts) > 1,
          f"large css arrives in {len(parts)} chunks under the 1 MiB message cap")
    write(proc, {"type": "css", "id": 8, "file": "../../../etc/passwd"})
    check(read(proc)["css"] == "", "host refuses a path outside the index")
    data = json.load(open(index_path))
    data["generatedAt"] = "rebuilt"
    json.dump(data, open(index_path, "w"))
    os.utime(index_path, (time.time() + 5, time.time() + 5))
    again = read(proc)
    check(again["type"] == "index" and again["gen"] != first["gen"],
          "a rebuilt index is pushed to the extension (live repaint)")
finally:
    proc.kill()
PY
"$bin" apply --no-fetch --quiet >/dev/null 2>&1 || true

note "extension install pieces"
python3 - "$here" <<'PY' || fail=1
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1] + "/lib")
from omaweb import browser, webext

def check(cond, label):
    print(("  ok   " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)

webext.ensure_key()
ext = webext.extension_id()
check(len(ext) == 32 and set(ext) <= set("abcdefghijklmnop"), "per-machine extension id")
check(webext.key_path().stat().st_mode & 0o077 == 0, "signing key is private (0600)")
policy = json.loads(webext.policy_json())
check(policy == {"ExtensionInstallForcelist": [f"{ext};file:///usr/local/share/omaweb/updates.xml"]},
      "policy uses ExtensionInstallForcelist, not Omarchy's ExtensionSettings")
check(not str(webext.staged_updates()).startswith(str(Path.home())),
      "policy points at the root-owned system copy, not the home")
calls = []
webext._sudo = lambda args, interactive: calls.append(args) or False
webext.stage_state = lambda: "outdated"
row = webext.stage(interactive=False)
check(row["state"] == "outdated (needs sudo)", "an outdated system copy waits for sudo")
check(calls and calls[0][:2] == ["install", "-d"], "system copy is made with install, root-owned")
from omaweb import reader as _r
check(_r.REGISTRY_URL.endswith("/darkreader/" + _r.PINNED_VERSION) and _r.PINNED_INTEGRITY.startswith("sha512-"),
      "Dark Reader is pinned by version and hash")
# An upgrade from before 1.7.59: a new id, the old extension answered only
# until the policy and system copy are in place.
import subprocess, tempfile
old = webext.old_key_path()
subprocess.run(["openssl", "genrsa", "-out", str(old), "2048"], check=True, capture_output=True)
old_id = webext.old_extension_id()
check(old_id and old_id != ext, "an upgrade gets a new extension id")
check(old_id not in webext.policy_json(), "the policy never names the old id")
both = json.loads(open(webext.install_hosts(["chrome"])[0]).read())["allowed_origins"]
check(both == [f"chrome-extension://{ext}/", f"chrome-extension://{old_id}/"],
      "host answers both ids until the policy is written")
saved = dict(webext.POLICY_DIRS)
a, b = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
webext.POLICY_DIRS.clear(); webext.POLICY_DIRS.update(chrome=a, chromium=b)
(a / webext.POLICY_FILE).write_text(webext.policy_json())
(b / webext.POLICY_FILE).write_text("{}")
webext.stage_state = lambda: "current"
check(not webext.retire_old_key() and old.exists(), "old key stays while a policy is stale")
(b / webext.POLICY_FILE).write_text(webext.policy_json())
webext.stage_state = lambda: "outdated"
check(not webext.retire_old_key() and old.exists(), "old key stays until the system copy is current")
webext.stage_state = lambda: "current"
check(webext.retire_old_key() and not old.exists(), "old key goes once every policy names the new id")
webext.POLICY_DIRS.clear(); webext.POLICY_DIRS.update(saved)
webext.remove_hosts()
written = webext.install_hosts(["chrome", "chromium"])
check(len(written) == 2, "host registered for chrome and chromium")
host = json.loads(open(written[0]).read())
check(host["allowed_origins"] == [f"chrome-extension://{ext}/"], "host only answers OmaWeb")
check(host["path"].endswith("bin/omaweb-host"), "host path points at the plugin")
check(webext.install_hosts(["chrome", "chromium"]) == [], "host registration is idempotent")
manifest = json.load(open(webext.source_dir() / "manifest.json"))
check(set(manifest["permissions"]) == {"nativeMessaging", "scripting", "webNavigation"},
      "extension asks only for messaging, scripting and navigation events")
check(not manifest.get("content_scripts"), "extension has no content scripts")
check(len(webext.remove_hosts()) == 2, "host registrations are removed")
PY

note "bundle scan"
mkdir -p "$XDG_CACHE_HOME/omarchy/omaweb/scan"
python3 - "$XDG_CACHE_HOME/omarchy/omaweb/bundle/import.json" \
  "$XDG_CACHE_HOME/omarchy/omaweb/scan/upstream.json" <<'PY'
import json, sys
raw = json.load(open(sys.argv[1]))
for entry in raw:
    data = entry.get("usercssData") or {}
    ns = str(data.get("namespace") or "").rstrip("/")
    if ns.rsplit("/", 1)[-1] == "github":
        data["version"] = "999.0.0"
        entry["sourceCode"] = str(entry.get("sourceCode") or "") + "\n/* scan check */\n"
        break
else:
    raise SystemExit("github style not found")
json.dump(raw, open(sys.argv[2], "w"))
PY
if "$bin" scan --offline --json >"$tmp/scan.json"; then
  if python3 - "$tmp/scan.json" <<'PY'; then
import json, sys
d = json.load(open(sys.argv[1]))
row = next((c for c in d["changes"] if c["id"] == "github"), None)
sys.exit(0 if d["offline"] and row and row["kind"] == "updated"
         and row["to"] == "999.0.0" else 1)
PY
    ok "scan reports an upstream change"
  else
    bad "scan missed the upstream change"
  fi
else
  bad "scan --offline"
fi
if [[ -s $XDG_STATE_HOME/omarchy/omaweb/scan.md ]]; then
  ok "scan writes a markdown report"
else
  bad "scan markdown report missing"
fi

note "theme switch"
sed -i 's/^mode = "dark"/mode = "light"/; s/^background = .*/background = "#eff1f5"/; s/^foreground = .*/foreground = "#4c4f69"/' \
  "$OMAWEB_THEME_DIR/colors.toml"
if OMAWEB_THEME_NAME="omaweb-check-light" "$bin" apply --no-fetch --quiet; then ok "apply (light)"; else bad "apply (light)"; fi
python3 - "$XDG_DATA_HOME/omaweb" "$here" <<'PY' || fail=1
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(pathlib.Path(sys.argv[2]) / "lib"))
from omaweb import darkreader
from omaweb.host import Index
index = json.loads((root / "index.json").read_text())

def check(cond, label):
    print(("  ok   " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)

check(index["theme"]["mode"] == "light", "theme is light")
host = Index()
host.load()
check(host.css("s/github/0.css").strip(), "enabled style still has css")
PY

note "lazy theme switch"
# A switch (sync) to a palette not built before compiles nothing: the host
# compiles a style when a page first asks, and it matches a full build.
sed -i 's/^accent = .*/accent = "#d20f39"/' "$OMAWEB_THEME_DIR/colors.toml"
if OMAWEB_THEME_NAME="omaweb-check-lazy" "$bin" sync >/dev/null 2>&1; then ok "sync (new palette)"; else bad "sync (new palette)"; fi
python3 - "$XDG_DATA_HOME/omaweb" "$here" <<'PY' || fail=1
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
sys.path.insert(0, str(pathlib.Path(sys.argv[2]) / "lib"))
from omaweb import build
from omaweb.host import Index
index = json.loads((root / "index.json").read_text())
css_root = pathlib.Path(index["cssRoot"])

def check(cond, label):
    print(("  ok   " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)

check((css_root / ".lazy").exists(), "sync builds lazily once the shape is known")
check(not (css_root / "s" / "github" / "0.css").exists(), "nothing compiled before a page asks")
host = Index()
host.load()
lazy = host.css("s/github/0.css")
check(lazy.strip(), "the host compiles a style on first ask")
build.lazy_idle(0)
(css_root / "s" / "github" / "0.css").rename(css_root / "lazy-github.css")
(css_root / ".lazy").unlink()
import os
os.environ["OMAWEB_THEME_NAME"] = "omaweb-check-lazy"
build.apply(no_fetch=True, quiet=True)
check((css_root / "s" / "github" / "0.css").read_text() == lazy, "on-demand css matches a full build")
check(not (css_root / ".lazy").exists(), "a full build clears the lazy mark")
PY

note "theme override (Chroma-style)"
alt="$XDG_CONFIG_HOME/omarchy/themes/omaweb-check-alt"
mkdir -p "$alt"
cat >"$alt/colors.toml" <<'TOML'
mode = "dark"
accent = "#ebbcba"
selection = "#403d52"
muted = "#6e6a86"
background = "#191724"
dark_background = "#1f1d2e"
darker_background = "#26233a"
foreground = "#e0def4"
red = "#eb6f92"
yellow = "#f6c177"
green = "#31748f"
cyan = "#9ccfd8"
blue = "#c4a7e7"
magenta = "#ebbcba"
TOML
before_build="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["build"])' "$XDG_DATA_HOME/omaweb/index.json")"
if "$bin" theme use omaweb-check-alt --quiet; then ok "theme use"; else bad "theme use"; fi
python3 - "$XDG_DATA_HOME/omaweb" "$XDG_CONFIG_HOME/omaweb/config.json" "$before_build" <<'PY' || fail=1
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
cfg = json.loads(pathlib.Path(sys.argv[2]).read_text())
index = json.loads((root / "index.json").read_text())

def check(cond, label):
    print(("  ok   " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)

check(cfg["theme"] == "omaweb-check-alt", "config pins the override")
check(index["theme"]["name"] == "omaweb-check-alt", "index names the override")
check(index["theme"]["mode"] == "dark", "override keeps its own mode")
check(index["theme"]["roles"]["base"] == "#191724", "override palette is used")
check(index["build"] != sys.argv[3], "override invalidates the build cache")
PY
if "$bin" theme show --json | python3 -c '
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d["name"] == "omaweb-check-alt" and d["auto"] is False and d["missing"] is False else 1)
'; then ok "theme show resolves the pin"; else bad "theme show did not resolve the pin"; fi
if "$bin" theme use definitely-not-a-theme --quiet 2>/dev/null; then
  bad "unknown theme accepted"
else
  ok "unknown theme rejected"
fi
if "$bin" theme auto --quiet; then ok "theme auto"; else bad "theme auto"; fi
python3 - "$XDG_DATA_HOME/omaweb" "$XDG_CONFIG_HOME/omaweb/config.json" <<'PY' || fail=1
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
cfg = json.loads(pathlib.Path(sys.argv[2]).read_text())
index = json.loads((root / "index.json").read_text())

def check(cond, label):
    print(("  ok   " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)

check(cfg["theme"] == "auto", "config returns to auto")
check(index["theme"]["name"] == "omaweb-check-dark", "auto follows the desktop again")
check(index["theme"]["mode"] == "light", "auto follows the desktop mode")
PY

"$bin" theme use omaweb-check-alt --quiet >/dev/null 2>&1 || bad "re-pin before desktop pick"
if "$bin" theme use omaweb-check-dark --quiet &&
  python3 -c 'import json, sys; sys.exit(0 if json.load(open(sys.argv[1]))["theme"] == "auto" else 1)' \
    "$XDG_CONFIG_HOME/omaweb/config.json"; then
  ok "using the desktop's own theme unpins (follows again)"
else
  bad "using the desktop's own theme left a pin"
fi

note "portable state"
python3 - "$here" "$tmp/state-bundle.json" <<'PY' || fail=1
import json, pathlib, sys
sys.path.insert(0, sys.argv[1] + "/lib")
from omaweb import build, config, state

def check(cond, label):
    print(("  ok   " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)

bundle_path = pathlib.Path(sys.argv[2])
original_cfg = config.load(create=True)
try:
    cfg = json.loads(json.dumps(original_cfg))
    cfg.setdefault("overrides", {})["state-test"] = True
    cfg.setdefault("darkreader", {})["unthemed"] = ["state-unthemed.test"]
    config.save(cfg)

    bundle = state.export_bundle()
    check(bundle["config"]["overrides"]["state-test"] is True,
          "state: export carries overrides")
    check("scan" not in bundle,
          "state: export is config only")
    pathlib.Path(bundle_path).write_text(json.dumps(bundle))

    config.save(original_cfg)

    state.import_bundle(bundle_path)
    merged = config.load(create=True)
    check(merged["overrides"].get("state-test") is True,
          "state: import merges config overrides")
    check("state-unthemed.test" in merged["darkreader"]["unthemed"],
          "state: import merges Dark Reader opt-outs")
finally:
    config.save(original_cfg)
    build.apply(quiet=True, no_fetch=True)
PY

note "pause and engine switches"
python3 - "$here" <<'PY' || fail=1
import sys
sys.path.insert(0, sys.argv[1] + "/lib")
from omaweb import config, reader
before = config.load(create=True)
def check(cond, label):
    print(("  ok   " if cond else "  FAIL ") + label)
    if not cond:
        raise SystemExit(1)
try:
    config.set_engine("modes", "site")
    check(reader.engines()["modes"] == "site", "engine modes site is kept")
    config.set_engine("paused", True)
    e = reader.engines()
    check(e["paused"] and not (e["styles"] or e["reader"] or e["remap"] or e["fixes"]),
          "pause stops every engine")
    check(reader.engines()["modes"] == "site", "pause keeps the other switches")
    config.set_engine("paused", False)
    check(not reader.engines()["paused"], "resume")
finally:
    config.save(before)
PY

note "root"
# sudo only ever runs from a terminal, one system command at a time; nothing
# asks it for anything in the background (no -n), and pkexec is never used.
if grep -rnE 'sudo[" ,]+-n|sudo -n|pkexec' "$here/lib" "$here/bin" "$here/install.sh" \
    "$here/uninstall.sh" "$here/omarchy" | grep -v ':[0-9]*:[[:space:]]*#' >/dev/null; then
  bad "no background sudo or pkexec"
else
  ok "no background sudo or pkexec"
fi
python3 - "$here" <<'PY' || fail=1
import sys, subprocess
sys.path.insert(0, sys.argv[1] + "/lib")
from omaweb import webext
calls = []
real = subprocess.run
subprocess.run = lambda *a, **k: calls.append(a) or real(["true"])
try:
    ok = webext._sudo(["true"], interactive=False)
finally:
    subprocess.run = real
print(("  ok   " if not ok and not calls else "  FAIL ") + "without a terminal, sudo is never run")
raise SystemExit(0 if not ok and not calls else 1)
PY

note "doctor"
if "$bin" doctor; then ok "doctor"; else bad "doctor"; fi

if python3 "$here/tests/atomic_write_links.py" "$here/lib/omaweb/util.py" >/dev/null; then
  ok "atomic_write: links kept, permissions kept"; else bad "atomic_write keeps links and permissions"; fi

if (( fail )); then
  printf '\nomaweb check: FAILED\n'
  exit 1
fi
printf '\nomaweb check: ok\n'
