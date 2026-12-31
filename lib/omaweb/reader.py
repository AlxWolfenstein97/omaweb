"""OmaWeb's reader engine: Dark Reader's page engine, run by OmaWeb's extension.

Catppuccin's userstyles only cover the sites they were written for. For every
other page OmaWeb can run Dark Reader's dynamic engine itself. Dark Reader
publishes that engine as an MIT-licensed library (the ``darkreader`` package
on npm), the same code its extension runs. OmaWeb keeps a copy of it, and of
Dark Reader's per-site fixes list, and updates both the way the Catppuccin
bundle is updated: at install, and at most once a week after
``omarchy update``.

The engine gets the live theme's colours, so a theme switch repaints these
pages too, with no settings import.

Two engines, two switches (config ``engines``):

* ``styles``: the Catppuccin userstyles. On by default.
* ``reader``: Dark Reader's engine on pages no enabled style covers.
  ``auto`` (the default) runs it unless the Dark Reader extension itself is
  installed in a browser profile, so the two never paint the same page.

Sites kept unthemed (``omaweb darkreader unthemed``) are skipped by both.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import tarfile
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import config, darkreader, util

# Dark Reader's engine, pinned to the release OmaWeb's patches were checked
# against, by version and npm's sha512. The extension then changes only when
# OmaWeb does. A weekly GitHub job (tests/darkreader_newest.py) says when a
# newer release fits; the pin moves in an OmaWeb update after that.
PINNED_VERSION = "4.9.135"
PINNED_INTEGRITY = ("sha512-h/gmS/KzY8HgmsgOSFh7ssJnsC5ymuhIwZqxksPKCS1K400OUJyjDPZN1L2YIrz"
                    "X+oezhVUNnCDZPfmPUvdJNA==")
REGISTRY_URL = f"https://registry.npmjs.org/darkreader/{PINNED_VERSION}"
LATEST_URL = "https://registry.npmjs.org/darkreader/latest"
FIXES_URL = ("https://raw.githubusercontent.com/darkreader/darkreader/main/"
             "src/config/dynamic-theme-fixes.config")

DARK_READER_ID = "eimadpbcbfnmbkopoojfekhnkhdbieeh"
STYLUS_ID = "clngdbkpkpeebahjckkjfobafhncgmne"

SCRIPT_NAME = "darkreader.js"


# --------------------------------------------------------------------------- paths

def root() -> Path:
    return util.share_dir() / "reader"


def script_path() -> Path:
    return root() / SCRIPT_NAME


def fixes_path() -> Path:
    return root() / "dynamic-theme-fixes.config"


def meta_path() -> Path:
    return root() / "meta.json"


def meta() -> dict[str, Any]:
    return util.read_json(meta_path(), {}) or {}


def available() -> bool:
    return script_path().is_file()


def version() -> str | None:
    return meta().get("version") if available() else None


# --------------------------------------------------------------------------- fetch

def _get(url: str, *, timeout: int = 60) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "OmaWeb/" + util.VERSION})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _check_integrity(data: bytes, integrity: str) -> None:
    """npm's ``dist.integrity`` is ``sha512-<base64 digest>``."""
    algo, _, expected = str(integrity or "").partition("-")
    if algo != "sha512" or not expected:
        raise ValueError(f"unexpected integrity value: {integrity!r}")
    actual = base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")
    if actual != expected:
        raise ValueError("Dark Reader package failed its integrity check")


def _unpack(tarball: bytes) -> dict[str, bytes]:
    """The two files OmaWeb keeps from the npm package, and nothing else."""
    wanted = {"package/darkreader.js": SCRIPT_NAME, "package/LICENSE": "LICENSE"}
    found: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz") as tar:
        for member in tar.getmembers():
            name = wanted.get(member.name)
            if name and member.isfile():
                handle = tar.extractfile(member)
                if handle:
                    found[name] = handle.read()
    if SCRIPT_NAME not in found:
        raise ValueError("darkreader.js missing from the npm package")
    return found


def fetch(*, quiet: bool = False) -> dict[str, Any]:
    """Bring the engine and its fixes up to date. Returns what changed.

    Network trouble is not fatal while a copy exists: pages keep the engine
    they have.
    """
    from . import bundle

    result: dict[str, Any] = {"engine": False, "fixes": False, "error": None}
    info = meta()
    try:
        if (info.get("version") != PINNED_VERSION or info.get("integrity") != PINNED_INTEGRITY
                or not available()):
            pkg = json.loads(_get(REGISTRY_URL).decode("utf-8"))
            dist = pkg.get("dist") or {}
            if str(pkg.get("version")) != PINNED_VERSION or dist.get("integrity") != PINNED_INTEGRITY:
                raise ValueError(f"npm's Dark Reader {PINNED_VERSION} isn't the one OmaWeb checked")
            tarball = _get(str(dist.get("tarball")), timeout=120)
            _check_integrity(tarball, PINNED_INTEGRITY)
            for name, data in _unpack(tarball).items():
                util.atomic_write(root() / name, data, mode=0o644)
            info.update({"version": PINNED_VERSION, "integrity": PINNED_INTEGRITY,
                         "license": pkg.get("license") or "MIT"})
            result["engine"] = True
        got = bundle.download(FIXES_URL, fixes_path(),
                              etag=None if not fixes_path().exists() else info.get("fixesEtag"),
                              last_modified=None if not fixes_path().exists()
                              else info.get("fixesLastModified"))
        if got.get("downloaded"):
            info.update({"fixesEtag": got.get("etag"),
                         "fixesLastModified": got.get("last_modified")})
            result["fixes"] = True
        info["checked_at"] = util.now()
    except Exception as exc:  # noqa: BLE001 - report, never break a theme switch
        result["error"] = f"{type(exc).__name__}: {exc}"
        if not available():
            if not quiet:
                print(f"omaweb: could not fetch Dark Reader's engine: {result['error']}")
            return result
    util.write_json(meta_path(), info)
    if not quiet:
        print(f"omaweb: Dark Reader engine {info.get('version')}"
              + (" (updated)" if result["engine"] else ""))
    return result


def age_days() -> float | None:
    from datetime import datetime, timezone
    stamp = meta().get("checked_at")
    if not stamp or not available():
        return None
    try:
        when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    return max(0.0, (datetime.now(timezone.utc) - when).total_seconds() / 86400)


# --------------------------------------------------------------------------- engines

def _extension_present(ext_id: str) -> bool:
    from . import webext
    for name in webext.CONFIG_ROOTS:
        for profile in webext._profile_dirs(name):  # noqa: SLF001 - same package
            if (profile / "Extensions" / ext_id).is_dir():
                return True
    return False


def dark_reader_installed() -> bool:
    return _extension_present(DARK_READER_ID)


def stylus_installed() -> bool:
    return _extension_present(STYLUS_ID)


def engines(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Which engines paint, after resolving ``auto``."""
    cfg = cfg if cfg is not None else config.load()
    setting = cfg.get("engines") or {}
    styles = bool(setting.get("styles", True))
    reader_setting = setting.get("reader", "auto")
    if reader_setting == "auto":
        reader = not dark_reader_installed()
    else:
        reader = bool(reader_setting)
    remap_setting = setting.get("remap", "auto")
    # The remap needs no Dark Reader download, only the extension's own code.
    # "auto" runs it only on the sites a fix opts in (@remap on), where it
    # measured better than the reader; True runs it first everywhere.
    if remap_setting == "auto":
        remap: bool | str = False if dark_reader_installed() else "sites"
    else:
        remap = bool(remap_setting)
    # "theme": every site follows the theme, whatever its own light/dark
    # switch says (Omarchy's way). "site": a site set to the other mode gets
    # the theme's made-up twin where a fix knows the site's mode.
    modes = setting.get("modes", "theme") if setting.get("modes") in ("theme", "site") else "theme"
    # omaweb pause: nothing paints until omaweb resume; the switches above
    # are kept as they were.
    paused = bool(setting.get("paused"))
    if paused:
        styles, reader, remap = False, False, False
    return {"styles": styles, "reader": reader and available(),
            "fixes": bool(setting.get("fixes", True)) and not paused, "remap": remap, "modes": modes,
            "paused": paused,
            "readerSetting": reader_setting, "readerAvailable": available(),
            "remapSetting": remap_setting}


# --------------------------------------------------------------------------- theme

# The Catppuccin roles the accent patch snaps colors to. OmaWeb's palette puts
# the theme accent in mauve, as every OmaWeb style uses it (@accentColor: mauve).
SNAP_ROLES = ("red", "peach", "yellow", "green", "teal", "mauve", "pink",
              "crust", "mantle", "base", "surface0", "surface1", "surface2",
              "overlay0", "overlay1", "overlay2", "subtext0", "subtext1", "text")


def theme(index: dict[str, Any]) -> dict[str, Any]:
    """The engine's theme: the theme's background, text and selection colours
    in Dark Reader's terms, plus its Catppuccin roles for the accent patch."""
    info = index.get("theme") or {}
    scheme = darkreader._scheme(info)  # noqa: SLF001
    mode = scheme.pop("mode")
    roles = info.get("roles") or {}
    snap = {role: roles[role] for role in SNAP_ROLES if roles.get(role)}
    out = {"mode": mode, "engine": "dynamicTheme", "styleSystemControls": mode == 1,
           **{k: v for k, v in scheme.items() if v}}
    if len(snap) == len(SNAP_ROLES):
        out["omawebRoles"] = snap
    return out


# --------------------------------------------------------------------------- accent patch
#
# Dark Reader only knows a background and a text color, and shifts each site's
# own colors toward them: a light-blue link stays light blue. The Catppuccin
# recipe instead gives each kind of color a palette role, with links on the
# accent. This patch wraps Dark Reader's three color functions: a colored
# (not gray) text becomes the theme's role color for its hue, blues and
# purples (links, visited links) the accent; a colored background or border
# keeps Dark Reader's lightness but takes the role's hue. Grays land on the
# theme's own gray steps, nearest by lightness: text on text..overlay0,
# backgrounds on crust..surface2, borders on surface0..overlay1. Applied when the extension is packed, so it follows every
# engine update; if Dark Reader renames these functions the engine ships
# unpatched and `omaweb doctor` says so.

PATCH_TARGETS = {
    "text": "function _modifyForegroundColor(rgb, theme) {",
    "background": "function _modifyBackgroundColor(rgb, theme) {",
    "border": "function _modifyBorderColor(rgb, theme) {",
}

PATCH_HELPER = r"""
    function __omawebHSL(r, g, b) {
        r /= 255; g /= 255; b /= 255;
        const max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2;
        if (max === min) return {h: 0, s: 0, l};
        const d = max - min, s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
        let h = max === r ? (g - b) / d + (g < b ? 6 : 0) : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
        return {h: h * 60, s, l};
    }
    function __omawebRGB(h, s, l) {
        const k = (n) => (n + h / 30) % 12, a = s * Math.min(l, 1 - l);
        const f = (n) => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)))));
        return [f(0), f(8), f(4)];
    }
    function __omawebParse(c) {
        if (c[0] === "#") {
            const n = parseInt(c.slice(1, 7), 16);
            return {r: n >> 16 & 255, g: n >> 8 & 255, b: n & 255, a: 1};
        }
        const m = c.match(/[\d.]+/g) || [];
        return {r: +m[0] || 0, g: +m[1] || 0, b: +m[2] || 0, a: m[3] == null ? 1 : +m[3]};
    }
    function __omawebRole(h) {
        if (h < 15 || h >= 345) return "red";
        if (h < 40) return "peach";
        if (h < 70) return "yellow";
        if (h < 165) return "green";
        if (h < 195) return "teal";
        if (h < 320) return "mauve";
        return "pink";
    }
    const __omawebGrays = {
        text: ["text", "subtext1", "subtext0", "overlay2", "overlay1", "overlay0"],
        background: ["crust", "mantle", "base", "surface0", "surface1", "surface2"],
        border: ["surface0", "surface1", "surface2", "overlay0", "overlay1"],
    };
    function __omawebLum(c) {
        return 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b;
    }
    function __omawebHex(c, a) {
        if (a === 1) return "#" + [c.r, c.g, c.b].map((v) => v.toString(16).padStart(2, "0")).join("");
        return `rgba(${c.r}, ${c.g}, ${c.b}, ${a})`;
    }
    function __omawebSnap(kind, rgb, theme, color) {
        const roles = theme && theme.omawebRoles;
        if (!roles || typeof color !== "string") return color;
        const src = __omawebHSL(rgb.r, rgb.g, rgb.b);
        // A gray, or a tint too faint to be a color: HSL saturation runs high on
        // pale creams and beiges (#f3efe8 is 30% saturated with 4% of actual
        // color), which then took a hue's role and came out brown. Chroma, the
        // color actually there, decides.
        const chroma = src.s * (1 - Math.abs(2 * src.l - 1));
        if (src.s < 0.24 || chroma < 0.12 || src.l < 0.12 || src.l > 0.95) {
            // A light theme on a page that was dark to begin with (a gaming
            // forum, black with light gray text): Dark Reader's light mode
            // keeps every color's lightness order, so the page stays dark, or
            // its panels go light under text left pale. Its grays are mirrored
            // instead: the darkest to base, the lightest to text, by the
            // theme's own steps between them. Fills and text both take the
            // whole ramp: a light button holding dark text (Suno's) turns dark
            // holding light, where their own steps met as gray on gray.
            if (theme.mode === 0 && theme.omawebDarkPage && roles.text && roles.base) {
                const out = __omawebParse(color);
                const lt = __omawebLum(__omawebParse(roles.text)), lb = __omawebLum(__omawebParse(roles.base));
                const want = lt + (1 - src.l) * (lb - lt);
                const names = kind === "background" || kind === "text"
                    ? [...__omawebGrays.background, ...__omawebGrays.text.slice().reverse()]
                    : __omawebGrays[kind] || [];
                let best = null, gap = Infinity;
                for (const name of names) {
                    const c = roles[name] && __omawebParse(roles[name]);
                    if (!c) continue;
                    const d = Math.abs(__omawebLum(c) - want);
                    if (d < gap) { gap = d; best = c; }
                }
                if (best) return __omawebHex(best, out.a);
            }
            // A gray: the theme's gray step closest to Dark Reader's result.
            const out = __omawebParse(color), want = __omawebLum(out);
            let best = null, gap = Infinity;
            for (const name of __omawebGrays[kind] || []) {
                const c = roles[name] && __omawebParse(roles[name]);
                if (!c) continue;
                const d = Math.abs(__omawebLum(c) - want);
                if (d < gap) { gap = d; best = c; }
            }
            if (best && gap <= 48) return __omawebHex(best, out.a);
            // A light theme: Dark Reader leaves a site's dark panels (an
            // unthemed navbar, a footer) on an off-palette mid gray, and their
            // light text light. Catppuccin's light recipe puts such panels on
            // mantle and their text on text (its Arch Wiki style does exactly
            // this for Arch's navbar), so they go there.
            if (theme.mode === 0 && (kind === "background" || kind === "text")) {
                const steps = (__omawebGrays[kind] || []).map((n) => roles[n] && __omawebLum(__omawebParse(roles[n]))).filter((v) => v != null);
                if (kind === "background" && want < Math.min(...steps)) return __omawebHex(__omawebParse(roles.mantle), out.a);
                if (kind === "text" && want > Math.max(...steps)) return __omawebHex(__omawebParse(roles.text), out.a);
            }
            // Far from every step (a light panel on a dark theme): leave it.
            return color;
        }
        const role = __omawebParse(roles[__omawebRole(src.h)] || "");
        const out = __omawebParse(color);
        let r, g, b;
        if (kind === "text") {
            [r, g, b] = [role.r, role.g, role.b];
        } else {
            const want = __omawebHSL(role.r, role.g, role.b);
            const have = __omawebHSL(out.r, out.g, out.b);
            [r, g, b] = __omawebRGB(want.h, Math.min(have.s, want.s), have.l);
        }
        // A dark theme: Dark Reader darkens a site's colored surfaces (a purple
        // hero, a blue band) but keeps their saturation, and the role's hue at
        // that lightness is a deep navy or plum no Catppuccin surface has. Its
        // tinted surfaces are the role mixed into a gray step (the remap engine
        // does the same), so a dark one lands there: the gray step nearest in
        // lightness, with as much of the role as the lightness asks.
        if (kind === "background" && theme.mode === 1) {
            const lo = __omawebLum(out);
            const steps = ["crust", "mantle", "base"].map((n) => roles[n] && __omawebParse(roles[n])).filter(Boolean);
            const top = roles.surface0 && __omawebLum(__omawebParse(roles.surface0));
            if (steps.length && top != null && lo < top) {
                const anchor = steps.reduce((x, y) => Math.abs(__omawebLum(y) - lo) < Math.abs(__omawebLum(x) - lo) ? y : x);
                const la = __omawebLum(anchor), lr = __omawebLum(role);
                const t = lr > la ? Math.max(0, Math.min(1, (lo - la) / (lr - la))) : 0;
                [r, g, b] = ["r", "g", "b"].map((k) => Math.round(anchor[k] + (role[k] - anchor[k]) * t));
            }
        }
        const a = out.a;
        if (a === 1) return "#" + [r, g, b].map((v) => v.toString(16).padStart(2, "0")).join("");
        return `rgba(${r}, ${g}, ${b}, ${a})`;
    }
"""


# Logos drawn as small SVG background images (archlinux.org's) keep the site's
# brand colors under Dark Reader, which only filters pictures as a whole. This
# rewrites a small SVG's colored fills and strokes to the theme role for their
# hue, as the accent patch does for colored text; grays, black and white keep
# theirs, and Dark Reader's own handling (inverting dark pictures) still runs
# for anything this leaves alone. Optional, like LIGHT_DARK.
#
# A picture addressed with a #fragment is one view of an SVG sprite sheet
# (mega.nz draws every file icon from one sheet with <view> entries). A copy
# made from the fetched file has lost that fragment and shows the whole sheet
# in the icon's box, so the recolored copy carries it on, and Dark Reader's
# own copies are not made for such pictures: they keep their address.
SVG_ANCHOR = """                    if (imageDetails) {
                        const bgImageValue = getBgImageValue("""

SVG_HOOK = """                    const __omawebView = !url.startsWith("data:") && url.includes("#") ? url.slice(url.indexOf("#")) : "";
                    if (imageDetails && !imageDetails.isDark) {
                        const __omawebSvgURL = __omawebSvgLogo(imageDetails, theme);
                        if (__omawebSvgURL) {
                            return `url("${((await tryConvertDataURLToBlobURL(__omawebSvgURL)) || __omawebSvgURL) + __omawebView}")`;
                        }
                    }
                    if (__omawebView) {
                        return `url("${url}")`;
                    }
"""

SVG_HELPER = r"""
    function __omawebSvgText(dataURL) {
        const comma = dataURL.indexOf(",");
        if (comma < 0) return null;
        const head = dataURL.slice(0, comma);
        let body = dataURL.slice(comma + 1);
        try {
            if (head.endsWith(";base64")) {
                body = new TextDecoder().decode(Uint8Array.from(atob(decodeURIComponent(body)), (ch) => ch.charCodeAt(0)));
            } else {
                body = decodeURIComponent(body);
            }
        } catch (e) {
            return null;
        }
        return body;
    }
    function __omawebSvgLogo(details, theme) {
        const roles = theme && theme.omawebRoles;
        const src = details && details.dataURL;
        if (!roles || details.isLarge || !src || !src.startsWith("data:image/svg+xml")) return null;
        const text = __omawebSvgText(src);
        if (!text || text.length > 200000) return null;
        // Colored parts take their hue's role. When there are any (a logo,
        // not a one-color icon Dark Reader handles), its grays follow
        // Catppuccin's logo recipe too (Arch Wiki style): black or white, the
        // logo's lettering, on text; the grays between on subtext1.
        let colored = false;
        const out = text.replace(
            /((?:fill|stroke|stop-color|flood-color|lighting-color)\s*[:=]\s*["']?\s*)(#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\))/g,
            (whole, lead, value) => {
                let hex = value;
                if (/^#[0-9a-f]{3,4}$/i.test(hex)) hex = "#" + [...hex.slice(1, 4)].map((ch) => ch + ch).join("");
                const c = __omawebParse(hex);
                const hsl = __omawebHSL(c.r, c.g, c.b);
                if (hsl.s < 0.24 || hsl.s * (1 - Math.abs(2 * hsl.l - 1)) < 0.12 || hsl.l < 0.12 || hsl.l > 0.95) {
                    const gray = hsl.l <= 0.15 || hsl.l >= 0.85 ? roles.text : roles.subtext1;
                    return gray ? lead + gray : whole;
                }
                const role = roles[__omawebRole(hsl.h)];
                if (!role) return whole;
                colored = true;
                return lead + role;
            });
        if (!colored) return null;
        return "data:image/svg+xml;base64," + btoa(String.fromCharCode(...new TextEncoder().encode(out)));
    }
"""


# Dark Reader rewrites a variable that holds a picture into a twin
# (--darkreader-bgimg--name) and points the rules it can read at the twin. A
# rule it can't read keeps the original: Chrome reports a nested rule's
# `background: ... var(--x) ...` shorthand with empty values (archlinux.org's
# logo), so that picture never changed. A variable holding url() is only ever
# a picture, so the original name takes the rewritten value too, and every
# rule using it follows. Optional, like LIGHT_DARK.
URL_VAR_ANCHOR = """                        declarations.push({
                            property,
                            value: modifiedValue
                        });
                    }
                    return declarations;"""

URL_VAR_HOOK = """                        declarations.push({
                            property,
                            value: modifiedValue
                        });
                        if (/url\\(/i.test(sourceValue)) {
                            declarations.push({property: varName, value: modifiedValue});
                        }
                    }
                    return declarations;"""


# A gradient clipped to the letters (background-clip: text) paints the text,
# but Dark Reader converts every gradient as a background: a black gradient
# headline stays black on the page it darkened (Microsoft 365's sign-in
# page). When the rule that holds the gradient clips it to text itself, its
# colors convert as text colors. The guard keeps the hook off an engine
# whose gradient colors stopped being plain background colors. Optional,
# like LIGHT_DARK.
INK_GUARD = """    function modifyGradientColor(rgb, theme) {
        return modifyBackgroundColor(rgb, theme);
    }"""

INK_ANCHOR = """            const getGradientModifier = (gradient) => {
                const {typeGradient, match, hasComma} = gradient;"""

INK_HOOK = """            const getGradientModifier = (gradient) => {
                const modifyGradientColor = __omawebTextClip(rule) ? modifyForegroundColor : modifyBackgroundColor;
                const {typeGradient, match, hasComma} = gradient;"""


# A `background` that names a variable can't be split into its parts by the
# browser, so Dark Reader gets it whole, swaps the variable for its twin and
# leaves the rest as written: in `background: #f6f8f0 var(--picture) center`
# the cream stays cream (the same sign-in page's hero), where the same color
# without the variable would have been converted. This converts the colors
# written out beside the variable too: top-level ones and the stops of
# gradients, never anything inside var() or url(). Optional, like LIGHT_DARK.
LITERAL_ANCHOR = """                            (fallback) => tryModifyBgColor(fallback, theme)
                        );
                        if (property === "box-shadow") {"""

LITERAL_HOOK = """                            (fallback) => tryModifyBgColor(fallback, theme)
                        );
                        if (property !== "box-shadow") {
                            return __omawebBgLiterals(variableReplaced, theme, rule);
                        }
                        if (property === "box-shadow") {"""

# The same declaration with its color written as rgb() or hsl() first:
# Dark Reader takes any value that starts that way for one color built from
# variables, finds it isn't one and leaves it. With more than one piece in a
# `background` it isn't a color, and goes the way above instead.
LITERAL_FIRST = ("""            const isConstructedColor = sourceValue.match(/^\\s*(rgb|hsl)a?\\(/);""",
                 """            const isConstructedColor = sourceValue.match(/^\\s*(rgb|hsl)a?\\(/) &&
                !(property === "background" && __omawebPieces(sourceValue.trim()).length > 1);""")

INK_HELPER = r"""
    function __omawebTextClip(rule) {
        try {
            const style = rule && rule.style;
            return Boolean(style) && /\btext\b/.test(
                style.getPropertyValue("background-clip") + " " + style.getPropertyValue("-webkit-background-clip"));
        } catch (e) {
            return false;
        }
    }
    // The top-level pieces of a CSS value, separators kept; functions and
    // quoted strings stay whole.
    function __omawebPieces(value) {
        const out = [];
        let depth = 0, quote = "", start = 0;
        for (let i = 0; i < value.length; i++) {
            const ch = value[i];
            if (quote) {
                if (ch === "\\") i++;
                else if (ch === quote) quote = "";
                continue;
            }
            if (ch === '"' || ch === "'") { quote = ch; continue; }
            if (ch === "(") { depth++; continue; }
            if (ch === ")") { depth = Math.max(0, depth - 1); continue; }
            if (depth === 0 && (ch === " " || ch === "," || ch === "/" || ch === "\n" || ch === "\t")) {
                if (i > start) out.push(value.slice(start, i));
                out.push(ch);
                start = i + 1;
            }
        }
        if (start < value.length) out.push(value.slice(start));
        return out;
    }
    function __omawebBgLiterals(value, theme, rule) {
        const modify = __omawebTextClip(rule) ? tryModifyTextColor : tryModifyBgColor;
        const color = (piece) => {
            const rgb = parseColorWithCache(piece);
            return rgb && rgb.a !== 0 ? modify(piece, theme) : piece;
        };
        const walk = (text) => __omawebPieces(text).map((piece) => {
            const open = piece.indexOf("(");
            if (open < 0) return /^(#[0-9a-f]{3,8}|[a-z]{3,})$/i.test(piece) ? color(piece) : piece;
            if (!piece.endsWith(")")) return piece;
            const name = piece.slice(0, open).toLowerCase();
            if (name.endsWith("-gradient")) return piece.slice(0, open + 1) + walk(piece.slice(open + 1, -1)) + ")";
            return /^(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)$/.test(name) && !piece.includes("var(") ? color(piece) : piece;
        }).join("");
        try {
            return walk(value);
        } catch (e) {
            return value;
        }
    }
"""


# Sites keep colors as bare HSL parts (--base-hsl: 240 4% 61%) and write
# hsl(var(--base-hsl) / 0.2). Where Dark Reader converts such parts on their
# own (a variable's fallback: hsl(var(--x, 0 0% 0%) / 0.12)), it reads them as
# RGB parts and writes RGB parts back into the hsl(): hsl(16, 16, 25 / 0.12)
# is no color, and the whole background or border is dropped (Discord's login
# fields lost their fill and outline). Parts with percentages are read as HSL
# and written back as HSL. Optional, like LIGHT_DARK.
HSL_PARTS = ("""    function handleRawColorValue(input, theme, modifyFunction) {
        const {isRaw, color} = parseRawColorValue(input);""",
             """    function handleRawColorValue(input, theme, modifyFunction) {
        const __omawebParts = __omawebHslIn(input);
        if (__omawebParts) {
            const out = parseColorWithCache(modifyFunction(__omawebParts, theme, false));
            if (out) return __omawebHslOut(out);
        }
        const {isRaw, color} = parseRawColorValue(input);""")

HSL_PARTS_HELPER = r"""
    function __omawebHslIn(input) {
        const m = typeof input === "string" && input.trim().match(/^(-?[\d.]+)(deg)?[\s,]+([\d.]+)%[\s,]+([\d.]+)%$/);
        return m ? parseColorWithCache(`hsl(${m[1]} ${m[3]}% ${m[4]}%)`) : null;
    }
    function __omawebHslOut(rgb) {
        const c = __omawebHSL(rgb.r, rgb.g, rgb.b);
        const r = (v) => Math.round(v * 10) / 10;
        return `${r(c.h)} ${r(c.s * 100)}% ${r(c.l * 100)}%`;
    }
"""


# A filled button (Log In, Sign up, Add Friend) is the accent with base text
# in every Catppuccin port, but Dark Reader's color functions see a color and
# nothing else: a brand-blue button and a brand-blue band look the same, and
# the dark-surface rule above turns both into a gray step. Dark Reader does
# know the rule each color comes from, so a rule whose element (the last part
# of its selector) is named btn or button (tryDiscordButton too), cta or
# primary keeps a real color as a fill: the role for its hue (blues and
# purples the accent), with base for the same rule's text. Colors written
# through variables (Discord's var(--control-primary-background-default), or
# a background: var(--accent) shorthand like noctalia.dev's) go
# the same way: where a variable is defined, a colored one also gets a fill
# twin (--darkreader-omaweb-fill--name) and an on-fill twin for text; a
# button rule asks for the twin first and falls back to Dark Reader's own
# color, so a gray variable stays as Dark Reader makes it. Grays, pale tints
# and see-through colors are never a fill. Optional, hook by hook, like
# LIGHT_DARK.
FILL_HOOKS = {
    "direct-bg": ("""            return (theme) => modifyBackgroundColor(rgb, theme);
        }
        if (prop.includes("border") || prop.includes("outline")) {""",
                  """            if (__omawebIsButton(rule)) {
                return (theme) => __omawebFill(rgb, theme) || modifyBackgroundColor(rgb, theme);
            }
            return (theme) => modifyBackgroundColor(rgb, theme);
        }
        if (prop.includes("border") || prop.includes("outline")) {"""),
    "direct-text": ("""        return (theme) => modifyForegroundColor(rgb, theme);
    }
    const imageDetailsCache = new Map();""",
                    """        if (prop === "color" && __omawebIsButton(rule)) {
            return (theme) => __omawebOnFill(rule, theme, modifyForegroundColor(rgb, theme));
        }
        return (theme) => modifyForegroundColor(rgb, theme);
    }
    const imageDetailsCache = new Map();"""),
    "var-bg": ("""                    return replaceCSSVariablesNames(
                        sourceValue,
                        (v) => wrapBgColorVariableName(v),
                        (fallback) => tryModifyBgColor(fallback, theme),
                        defaultFallback
                    );""",
               """                    return __omawebFillVar(sourceValue, rule, replaceCSSVariablesNames(
                        sourceValue,
                        (v) => wrapBgColorVariableName(v),
                        (fallback) => tryModifyBgColor(fallback, theme),
                        defaultFallback
                    ));"""),
    "var-bg-shorthand": ("""                        return variableReplaced;
                    };
                    const modified = modify();""",
                         """                        return property === "background"
                            ? __omawebFillVar(sourceValue, rule, variableReplaced)
                            : variableReplaced;
                    };
                    const modified = modify();"""),
    # The same, when the background-literals hook above returns first.
    "var-bg-literal": ("""                            return __omawebBgLiterals(variableReplaced, theme, rule);""",
                       """                            return property === "background"
                                ? __omawebFillVar(sourceValue, rule, __omawebBgLiterals(variableReplaced, theme, rule))
                                : __omawebBgLiterals(variableReplaced, theme, rule);"""),
    "var-text": ("""                    return replaceCSSVariablesNames(
                        sourceValue,
                        (v) => wrapTextColorVariableName(v),
                        (fallback) => tryModifyTextColor(fallback, theme),
                        defaultFallback
                    );""",
                 """                    const __omawebText = replaceCSSVariablesNames(
                        sourceValue,
                        (v) => wrapTextColorVariableName(v),
                        (fallback) => tryModifyTextColor(fallback, theme),
                        defaultFallback
                    );
                    return __omawebIsButton(rule) ? __omawebOnFill(rule, theme, __omawebText) : __omawebText;"""),
    "rule-self": ("""                    let modRule = null;
                    if (modDecs.length > 0) {""",
                  """                    __omawebOnFillSelf(rule, theme, modDecs);
                    let modRule = null;
                    if (modDecs.length > 0) {"""),
    "var-define": ("""                    addModifiedValue(
                        VAR_TYPE_BG_COLOR,
                        wrapBgColorVariableName,
                        tryModifyBgColor
                    );""",
                   """                    addModifiedValue(
                        VAR_TYPE_BG_COLOR,
                        wrapBgColorVariableName,
                        tryModifyBgColor
                    );
                    if (this.isVarType(varName, VAR_TYPE_BG_COLOR)) {
                        __omawebFillTwins(varName, sourceValue, theme, declarations, this.unstableVarValues);
                    }"""),
}

FILL_HELPER = r"""
    function __omawebIsButton(rule) {
        const sel = rule && rule.selectorText;
        if (!sel) return false;
        return sel.split(",").some((s) => {
            const last = s.trim().split(/\s*[\s>+~]\s*/).pop().replace(/::?[a-z-]+(\([^)]*\))?/gi, "");
            return /btn|button/i.test(last) || /(^|[^a-z0-9])cta($|[^a-z0-9])|(^|[^a-z0-9])primary($|[^a-z0-9])/i.test(last);
        });
    }
    function __omawebFill(rgb, theme) {
        const roles = theme && theme.omawebRoles;
        if (!roles || !rgb || (rgb.a != null && rgb.a < 0.6)) return null;
        const src = __omawebHSL(rgb.r, rgb.g, rgb.b);
        const chroma = src.s * (1 - Math.abs(2 * src.l - 1));
        if (src.s < 0.35 || chroma < 0.25) return null;
        return roles[__omawebRole(src.h)] || null;
    }
    function __omawebFillValue(value, theme) {
        const rgb = typeof value === "string" ? parseColorWithCache(value.trim()) : null;
        return rgb ? __omawebFill(rgb, theme) : null;
    }
    function __omawebSingleVar(value) {
        const m = typeof value === "string" && value.trim().match(/^var\(\s*(--[\w-]+)\s*\)$/);
        return m ? m[1] : null;
    }
    function __omawebFillVar(sourceValue, rule, normal) {
        const name = __omawebIsButton(rule) && __omawebSingleVar(sourceValue);
        return name ? `var(--darkreader-omaweb-fill${name}, ${normal})` : normal;
    }
    function __omawebOnFill(rule, theme, normal) {
        const roles = theme && theme.omawebRoles;
        if (!roles || !rule || !rule.style) return normal;
        const bg = rule.style.getPropertyValue("background-color") || rule.style.getPropertyValue("background");
        const name = __omawebSingleVar(bg);
        if (name) return `var(--darkreader-omaweb-onfill${name}, ${normal})`;
        if (__omawebFillValue(bg, theme)) return roles.base;
        return `var(--darkreader-omaweb-onfill-self, ${normal})`;
    }
    // Base button rule and color variant as two rules (.button sets the white
    // text, .primary the green): the rule with the fill marks the element, and
    // a button rule's text reads the mark. Any other solid background clears
    // it, so a dark menu inside a filled bar keeps its own text.
    function __omawebOnFillSelf(rule, theme, decs) {
        if (!theme || !theme.omawebRoles || !rule || !rule.style) return;
        const bg = rule.style.getPropertyValue("background-color") || rule.style.getPropertyValue("background");
        if (!bg) return;
        const name = __omawebIsButton(rule) && __omawebSingleVar(bg);
        if (name) {
            // A fill named by a variable: its on-fill twin is the mark, and
            // no twin (a gray) is no mark. For the button's other rules, a
            // :hover that sets the text again and not the fill.
            const mark = "--darkreader-omaweb-onfill-self";
            decs.push({property: mark, important: false, sourceValue: bg, value: () => ({
                declarations: [{property: mark, value: `var(--darkreader-omaweb-onfill${name})`}],
                onTypeChange: {addListener() {}, removeListeners() {}},
            })});
            return;
        }
        if (bg.includes("var(")) return;
        let rgb = null;
        try { rgb = parseColorWithCache(bg.trim()); } catch (e) { return; }
        if (!rgb || (rgb.a != null && rgb.a < 0.6)) return;
        const fill = __omawebIsButton(rule) && __omawebFill(rgb, theme);
        const prop = "--darkreader-omaweb-onfill-self";
        decs.push({property: prop, important: false, sourceValue: bg, value: (t) => ({
            declarations: [{property: prop, value: fill && t && t.omawebRoles ? t.omawebRoles.base : "initial"}],
            onTypeChange: {addListener() {}, removeListeners() {}},
        })});
    }
    function __omawebFillTwins(varName, sourceValue, theme, declarations, varValues) {
        const roles = theme && theme.omawebRoles;
        if (!roles) return;
        const ref = __omawebSingleVar(sourceValue);
        if (ref) {
            declarations.push({property: `--darkreader-omaweb-fill${varName}`, value: `var(--darkreader-omaweb-fill${ref})`});
            declarations.push({property: `--darkreader-omaweb-onfill${varName}`, value: `var(--darkreader-omaweb-onfill${ref})`});
            return;
        }
        // A color built from variables (hsl(var(--h) calc(var(--s) * 85%) ...)):
        // its values filled in, as Dark Reader does for its own twins.
        let value = sourceValue;
        if (/var\(/.test(value)) {
            value = varValues && typeof insertVarValues === "function" ? insertVarValues(value, varValues) : null;
            if (!value || /var\(/.test(value)) return;
        }
        const fill = __omawebFillValue(value, theme);
        if (fill) {
            declarations.push({property: `--darkreader-omaweb-fill${varName}`, value: fill});
            declarations.push({property: `--darkreader-omaweb-onfill${varName}`, value: roles.base});
        }
    }
"""


# Dark Reader reads light-dark(a, b) only when a and b are color names or
# functions, so light-dark(#fff, #131314) (how Google's Material 3 apps write
# their palette) isn't a color to it: those variables keep the site's own dark
# mode instead of the theme. This lets hex colors through too. It also takes
# the light half always: Dark Reader's color functions turn a light site's
# colors into the theme's, so the dark half, darkened again, landed a step
# low (the page on crust, its text on subtext1). Optional: if upstream
# changes these lines, the rest of the patch still applies.
LIGHT_DARK = (r"/^light-dark\(\s*([a-z]+(\(.*\))?),\s*([a-z]+(\(.*\))?)\s*\)$/",
              r"/^light-dark\(\s*([a-z]+(\(.*\))?|#[0-9a-f]{3,8}),\s*([a-z]+(\(.*\))?|#[0-9a-f]{3,8})\s*\)$/")

LIGHT_HALF = re.compile(r"(const schemeColor = )isSystemDarkModeEnabled\(\)\s*\?\s*match\[3\]\s*:\s*match\[1\];")


# A color built from variables (rgb(var(--r) var(--g) var(--b)), hsl(var(--h)
# ...)) Dark Reader fills in from the variables' values and then recolors;
# it only knows rgb() and hsl() for that. Others built the same way
# (IPS forums: oklch(calc(19% + 19% * var(--i-base-l)) ...)) went through
# untouched, so on a light theme their dark page stayed dark under bars the
# reader had made light. The modern color functions take the same path; the
# canvas Dark Reader reads them with takes calc() inside them. Optional.
# Dark Reader's fallback paints the page color on both html and body. The
# root already fills the whole window, and a painted body covers anything a
# site lays behind its content (z-index -1): Zillow's hero photo vanished and
# left its white headline on the light page. The root alone paints the page.
BODY_UNDER = ('isIFrame ? "" : "html, body",', 'isIFrame ? "" : "html",')


CONSTRUCTED = (r"value.match(/^\s*(rgb|hsl)a?\(/)",
               r"value.match(/^\s*(rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(/)")


def patch_script(text: str) -> tuple[str, bool]:
    """Dark Reader's engine with the accent patch, and whether it applied."""
    if any(text.count(anchor) != 1 for anchor in PATCH_TARGETS.values()):
        return text, False
    if text.count(LIGHT_DARK[0]) == 1:
        text = text.replace(*LIGHT_DARK)
    text = LIGHT_HALF.sub(r"\1match[1];", text, count=1)
    if text.count(CONSTRUCTED[0]) == 1:
        text = text.replace(*CONSTRUCTED)
    if text.count(BODY_UNDER[0]) == 1:
        text = text.replace(*BODY_UNDER)
    for kind, anchor in PATCH_TARGETS.items():
        name = anchor.split("(")[0].split()[-1]
        inner = f"__omaweb{name}"
        text = text.replace(anchor, (
            f"function {name}(rgb, theme) {{\n"
            f"        return __omawebSnap(\"{kind}\", rgb, theme, {inner}(rgb, theme));\n"
            f"    }}\n    function {inner}(rgb, theme) {{"))
    marker = PATCH_TARGETS["text"].replace("_modifyForegroundColor", "__omaweb_modifyForegroundColor")
    helpers = PATCH_HELPER
    if text.count(URL_VAR_ANCHOR) == 1:
        text = text.replace(URL_VAR_ANCHOR, URL_VAR_HOOK, 1)
    if text.count(SVG_ANCHOR) == 1:
        text = text.replace(SVG_ANCHOR, SVG_HOOK + SVG_ANCHOR, 1)
        helpers += SVG_HELPER
    ink = text.count(INK_GUARD) == 1 and text.count(INK_ANCHOR) == 1
    literal = text.count(LITERAL_ANCHOR) == 1
    if ink:
        text = text.replace(INK_ANCHOR, INK_HOOK, 1)
    if literal:
        text = text.replace(LITERAL_ANCHOR, LITERAL_HOOK, 1)
        if text.count(LITERAL_FIRST[0]) == 1:
            text = text.replace(*LITERAL_FIRST)
    if ink or literal:
        helpers += INK_HELPER
    fills = [hook for hook in FILL_HOOKS.values() if text.count(hook[0]) == 1]
    for anchor, hook in fills:
        text = text.replace(anchor, hook, 1)
    if fills:
        helpers += FILL_HELPER
    if text.count(HSL_PARTS[0]) == 1:
        text = text.replace(*HSL_PARTS)
        helpers += HSL_PARTS_HELPER
    text = text.replace(marker, helpers + "    " + marker, 1)
    return text, True


def packed_script() -> tuple[bytes, bool]:
    """What goes into the extension as darkreader.js."""
    text, ok = patch_script(script_path().read_text(encoding="utf-8"))
    return text.encode("utf-8"), ok


def skip_patterns(cfg: dict[str, Any] | None = None) -> list[str]:
    """Sites the reader leaves alone: the user's unthemed list."""
    return sorted(set(darkreader.user_patterns(cfg if cfg is not None else config.load())))


# --------------------------------------------------------------------------- url patterns
#
# Dark Reader's own site-pattern rules (src/utils/url.ts): host parts compare
# from the right with * as a wildcard; a two-part-or-longer host matches itself
# and its www. form, not other subdomains; path parts compare from the left.

def _prepare_url(url: str) -> tuple[list[str], list[str], str, str] | None:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        port = str(parsed.port or "")
    except ValueError:
        return None
    path = [p for p in (parsed.path or "/").split("/")[1:]]
    if path and not path[-1]:
        path.pop()
    return host.split(".")[::-1], path, port, (parsed.scheme + ":") if parsed.scheme else ""


def _prepare_pattern(pattern: str) -> dict[str, Any] | None:
    if not pattern:
        return None
    exact_start, exact_end = pattern.startswith("^"), pattern.endswith("$")
    pattern = pattern[1 if exact_start else 0: -1 if exact_end else None]
    protocol = ""
    at = pattern.find("://")
    if at > 0:
        protocol, pattern = pattern[:at + 1], pattern[at + 3:]
    slash = pattern.find("/")
    host = pattern if slash < 0 else pattern[:slash]
    port = "*"
    if ":" in host and not host.startswith("["):
        host, port = host.rsplit(":", 1)
    path = [] if slash < 0 else pattern[slash + 1:].split("/")
    if path and not path[-1]:
        path.pop()
    return {"host": host.lower().split(".")[::-1], "path": path, "port": port,
            "protocol": protocol, "exactStart": exact_start, "exactEnd": exact_end}


def url_matches(url: str, pattern: str) -> bool:
    if pattern.startswith("/") and pattern.endswith("/") and len(pattern) > 2:
        try:
            return re.search(pattern[1:-1], url, re.IGNORECASE) is not None
        except re.error:
            return False
    u, p = _prepare_url(url), _prepare_pattern(pattern)
    if not u or not p:
        return False
    u_host, u_path, u_port, u_protocol = u
    if (len(p["host"]) > len(u_host)
            or (p["exactStart"] and len(p["host"]) != len(u_host))
            or (p["exactEnd"] and len(p["path"]) != len(u_path))
            or (p["port"] != "*" and p["port"] != u_port)
            or (p["protocol"] and p["protocol"] != u_protocol)):
        return False
    for mine, theirs in zip(p["host"], u_host):
        if mine != "*" and mine != theirs:
            return False
    if (len(p["host"]) >= 2 and p["host"][-1] != "*"
            and (len(p["host"]) < len(u_host) - 1
                 or (len(p["host"]) == len(u_host) - 1 and u_host[-1] != "www"))):
        return False
    if not p["path"]:
        return True
    if len(p["path"]) > len(u_path):
        return False
    return all(mine == "*" or mine == theirs for mine, theirs in zip(p["path"], u_path))


# --------------------------------------------------------------------------- fixes

COMMANDS = {
    "INVERT": "invert",
    "CSS": "css",
    "IGNORE INLINE STYLE": "ignoreInlineStyle",
    "IGNORE IMAGE ANALYSIS": "ignoreImageAnalysis",
    "IGNORE CSS URL": "ignoreCSSUrl",
}
_SEPARATOR = re.compile(r"^=+$", re.MULTILINE)


def parse_fixes(text: str) -> list[dict[str, Any]]:
    """Dark Reader's ``dynamic-theme-fixes.config``, as its own parser reads it."""
    fixes: list[dict[str, Any]] = []
    for block in _SEPARATOR.split(text.replace("\r", "")):
        lines = block.strip().split("\n")
        if not lines or not lines[0].strip():
            continue
        urls: list[str] = []
        i = 0
        while i < len(lines) and lines[i].strip() and lines[i].strip() not in COMMANDS:
            urls.append(lines[i].strip())
            i += 1
        fix: dict[str, Any] = {"url": urls}
        command, values = None, []

        def flush() -> None:
            if command:
                key = COMMANDS[command]
                fix[key] = ("\n".join(values).strip() if key == "css"
                            else [v.strip() for v in values if v.strip()])

        for line in lines[i:]:
            if line.strip() in COMMANDS:
                flush()
                command, values = line.strip(), []
            else:
                values.append(line)
        flush()
        if urls:
            fixes.append(fix)
    return fixes


_fix_cache: tuple[float, list[dict[str, Any]]] | None = None


def load_fixes() -> list[dict[str, Any]]:
    global _fix_cache
    path = fixes_path()
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return []
    if _fix_cache is None or _fix_cache[0] != stamp:
        _fix_cache = (stamp, parse_fixes(path.read_text(encoding="utf-8")))
    return _fix_cache[1]


def fix_for(url: str, fixes: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """The generic fix plus the most relevant site fix, combined like Dark Reader."""
    fixes = fixes if fixes is not None else load_fixes()
    if not fixes or fixes[0]["url"][:1] != ["*"]:
        return None
    best, best_len = None, 0
    for fix in fixes[1:]:
        if any(url_matches(url, pattern) for pattern in fix["url"]):
            specificity = len(fix["url"][0])
            if best is None or specificity > best_len:
                best, best_len = fix, specificity
    chosen = [fixes[0]] + ([best] if best else [])
    return {
        "invert": [v for f in chosen for v in f.get("invert") or []],
        "css": "\n".join(f["css"] for f in chosen if f.get("css")),
        "ignoreInlineStyle": [v for f in chosen for v in f.get("ignoreInlineStyle") or []],
        "ignoreImageAnalysis": [v for f in chosen for v in f.get("ignoreImageAnalysis") or []],
        "ignoreCSSUrl": [v for f in chosen for v in f.get("ignoreCSSUrl") or []],
    }

