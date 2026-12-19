"""The family's color recipe: an Omarchy colors.toml onto Catppuccin's 26 roles.

Catppuccin's ports name their colors by role (base, surface0, text, mauve...);
an Omarchy theme file names fewer. Colors the theme names map straight across,
a Catppuccin flavor fills the rest exactly, any other theme gets blends of its
own colors, and mauve is the theme's accent. Self-contained on purpose: OmaWeb
uses it, and OmaSteam and OmaChat carry an exact copy that their checks
compare against OmaWeb's, so one plugin can work without the others and they
still match.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

ROLE_NAMES = (
    "rosewater", "flamingo", "pink", "mauve", "red", "maroon", "peach",
    "yellow", "green", "teal", "sky", "sapphire", "blue", "lavender",
    "text", "subtext1", "subtext0", "overlay2", "overlay1", "overlay0",
    "surface2", "surface1", "surface0", "base", "mantle", "crust",
)


_HEX = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def norm_hex(value: str, fallback: str = "#000000") -> str:
    """Return a 6 digit lower-case hex colour (alpha dropped)."""
    m = _HEX.match(str(value or "").strip())
    if not m:
        return fallback
    h = m.group(1).lower()
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return "#" + h[:6]


def hex_rgb(value: str) -> tuple[int, int, int]:
    h = norm_hex(value).lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def blend(a: str, b: str, p: float = 0.5) -> str:
    ar, ag, ab = hex_rgb(a)
    br, bg, bb = hex_rgb(b)
    return "#%02x%02x%02x" % (
        round(ar * (1 - p) + br * p),
        round(ag * (1 - p) + bg * p),
        round(ab * (1 - p) + bb * p),
    )


def _parse_simple_toml(text: str) -> dict[str, str]:
    """Tiny fallback for machines without tomllib (Python < 3.11)."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        m = re.match(r'([A-Za-z0-9_-]+)\s*=\s*"([^"]*)"', line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def read_colors(path: Path) -> tuple[dict[str, str], str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}, ""
    try:
        import tomllib  # type: ignore

        data = tomllib.loads(text)
    except Exception:
        data = _parse_simple_toml(text)
    colors = {str(k): str(v) for k, v in data.items() if isinstance(v, (str, int, float))}
    return colors, text


# Catppuccin's own palette (catppuccin/palette 1.8.0, MIT). A theme whose named
# colors are one of these flavors gets that flavor's exact values for the
# roles Omarchy's theme file has no key for.
CATPPUCCIN = {
    "latte": {"rosewater": "#dc8a78", "flamingo": "#dd7878", "pink": "#ea76cb", "mauve": "#8839ef", "red": "#d20f39", "maroon": "#e64553", "peach": "#fe640b", "yellow": "#df8e1d", "green": "#40a02b", "teal": "#179299", "sky": "#04a5e5", "sapphire": "#209fb5", "blue": "#1e66f5", "lavender": "#7287fd", "text": "#4c4f69", "subtext1": "#5c5f77", "subtext0": "#6c6f85", "overlay2": "#7c7f93", "overlay1": "#8c8fa1", "overlay0": "#9ca0b0", "surface2": "#acb0be", "surface1": "#bcc0cc", "surface0": "#ccd0da", "base": "#eff1f5", "mantle": "#e6e9ef", "crust": "#dce0e8"},
    "frappe": {"rosewater": "#f2d5cf", "flamingo": "#eebebe", "pink": "#f4b8e4", "mauve": "#ca9ee6", "red": "#e78284", "maroon": "#ea999c", "peach": "#ef9f76", "yellow": "#e5c890", "green": "#a6d189", "teal": "#81c8be", "sky": "#99d1db", "sapphire": "#85c1dc", "blue": "#8caaee", "lavender": "#babbf1", "text": "#c6d0f5", "subtext1": "#b5bfe2", "subtext0": "#a5adce", "overlay2": "#949cbb", "overlay1": "#838ba7", "overlay0": "#737994", "surface2": "#626880", "surface1": "#51576d", "surface0": "#414559", "base": "#303446", "mantle": "#292c3c", "crust": "#232634"},
    "macchiato": {"rosewater": "#f4dbd6", "flamingo": "#f0c6c6", "pink": "#f5bde6", "mauve": "#c6a0f6", "red": "#ed8796", "maroon": "#ee99a0", "peach": "#f5a97f", "yellow": "#eed49f", "green": "#a6da95", "teal": "#8bd5ca", "sky": "#91d7e3", "sapphire": "#7dc4e4", "blue": "#8aadf4", "lavender": "#b7bdf8", "text": "#cad3f5", "subtext1": "#b8c0e0", "subtext0": "#a5adcb", "overlay2": "#939ab7", "overlay1": "#8087a2", "overlay0": "#6e738d", "surface2": "#5b6078", "surface1": "#494d64", "surface0": "#363a4f", "base": "#24273a", "mantle": "#1e2030", "crust": "#181926"},
    "mocha": {"rosewater": "#f5e0dc", "flamingo": "#f2cdcd", "pink": "#f5c2e7", "mauve": "#cba6f7", "red": "#f38ba8", "maroon": "#eba0ac", "peach": "#fab387", "yellow": "#f9e2af", "green": "#a6e3a1", "teal": "#94e2d5", "sky": "#89dceb", "sapphire": "#74c7ec", "blue": "#89b4fa", "lavender": "#b4befe", "text": "#cdd6f4", "subtext1": "#bac2de", "subtext0": "#a6adc8", "overlay2": "#9399b2", "overlay1": "#7f849c", "overlay0": "#6c7086", "surface2": "#585b70", "surface1": "#45475a", "surface0": "#313244", "base": "#1e1e2e", "mantle": "#181825", "crust": "#11111b"},
}
# The theme keys that say which flavor a theme is, and their Catppuccin roles.
FLAVOR_KEYS = (("background", "base"), ("foreground", "text"), ("red", "red"), ("yellow", "yellow"),
               ("green", "green"), ("cyan", "teal"), ("blue", "blue"), ("magenta", "pink"))
# Roles a Catppuccin flavor fills exactly; the rest come from the theme file.
FLAVOR_FILLS = ("rosewater", "flamingo", "maroon", "sky", "sapphire", "lavender",
                "subtext0", "overlay2", "overlay1")


def catppuccin_flavor(theme: dict[str, str]) -> str | None:
    """The Catppuccin flavor a theme's named colors are, if any."""
    for name, flavor in CATPPUCCIN.items():
        if all(norm_hex(theme.get(key) or "", "") == flavor[role] for key, role in FLAVOR_KEYS):
            return name
    return None


def _pick(theme: dict[str, str], *keys: str, default: str = "#000000") -> str:
    for key in keys:
        value = theme.get(key)
        if value:
            return norm_hex(value, default)
    return default


def roles_for(theme: dict[str, str], mode: str | None = None) -> dict[str, str]:
    """Return the 26 Catppuccin role colours for an Omarchy palette."""
    base = _pick(theme, "background", default="#1e1e2e")
    mantle = _pick(theme, "dark_background", "background", default=base)
    crust = _pick(theme, "darker_background", "dark_background", default=mantle)
    text = _pick(theme, "foreground", default="#cdd6f4")
    sub1 = _pick(theme, "light_foreground", "foreground", default=text)
    sub0 = _pick(theme, "dark_foreground", "muted", "foreground", default=text)
    muted = _pick(theme, "muted", "dark_foreground", default=sub0)
    selection = _pick(theme, "selection", "lighter_background", default=blend(base, mantle))

    accent = _pick(theme, "accent", "blue", default="#89b4fa")
    red = _pick(theme, "red", default="#f38ba8")
    yellow = _pick(theme, "yellow", default="#f9e2af")
    green = _pick(theme, "green", default="#a6e3a1")
    cyan = _pick(theme, "cyan", "teal", default="#94e2d5")
    blue = _pick(theme, "blue", "accent", default=accent)
    magenta = _pick(theme, "magenta", "pink", default="#f5c2e7")
    orange = _pick(theme, "orange", "yellow", default=yellow)

    lighter = _pick(theme, "lighter_background", default=blend(base, selection, 0.45))
    over0 = _pick(theme, "dark_foreground", "muted", default=blend(sub1, muted, 0.5))

    # Slots Omarchy has map straight across, as in OmaOBS: surface0..2 are
    # lighter_background, selection and muted, overlay0 is dark_foreground.
    # Catppuccin's text ramp is linear between subtext1 and overlay0 (in every
    # flavor), so subtext0, overlay2 and overlay1 are its quarter points. The
    # accents Omarchy lacks are the two-color blends closest to Catppuccin's
    # Mocha and Latte together (tests/catppuccin_parity.py). Deterministic, so
    # the same colors.toml always produces the same CSS.
    surface0 = lighter if lighter != base else blend(base, selection, 0.45)
    surface1 = selection if selection != base else blend(base, mantle, 0.5)
    surface2 = muted
    # Light themes, as in OmaOBS: Catppuccin's ladder runs away from base in
    # every flavor, and Omarchy's light lighter_background sits past base's
    # far side (Latte's is Catppuccin's crust). There selection is surface0,
    # muted surface2, and surface1 the step between them, as in Latte itself.
    if mode == "light" and selection != base:
        surface0 = selection
        surface1 = blend(selection, muted, 0.5)

    roles = {
        "rosewater": blend(magenta, yellow, 0.45),
        "flamingo": blend(magenta, yellow, 0.45),
        "pink": magenta,
        "mauve": accent,
        "red": red,
        "maroon": blend(red, magenta, 0.3),
        "peach": orange,
        "yellow": yellow,
        "green": green,
        "teal": cyan,
        "sky": blend(cyan, blue, 0.35),
        "sapphire": blend(blue, cyan, 0.45),
        "blue": blue,
        "lavender": blend(blue, magenta, 0.35),
        "text": text,
        "subtext1": sub1,
        "subtext0": blend(sub1, over0, 0.25),
        "overlay2": blend(sub1, over0, 0.5),
        "overlay1": blend(sub1, over0, 0.75),
        "overlay0": over0,
        "surface2": surface2,
        "surface1": surface1,
        "surface0": surface0,
        "base": base,
        "mantle": mantle,
        "crust": crust,
        # Not a Catppuccin role: the raw muted shade, used for Dark Reader's
        # selection (the same slot Catppuccin's own recipe uses).
        "muted": muted,
    }
    flavor = catppuccin_flavor(theme)
    if flavor:
        roles.update({role: CATPPUCCIN[flavor][role] for role in FLAVOR_FILLS})
    return roles


def theme_mode(theme: dict[str, str], fallback: str = "dark") -> str:
    mode = str(theme.get("mode", fallback)).strip().lower()
    return "light" if mode == "light" else "dark"


def theme_roots() -> list[Path]:
    """Where Omarchy installs themes, your own first."""
    base = os.environ.get("XDG_CONFIG_HOME")
    roots = [(Path(base).expanduser() if base else Path.home() / ".config") / "omarchy" / "themes"]
    omarchy = os.environ.get("OMARCHY_PATH")
    if omarchy:
        roots.append(Path(omarchy).expanduser() / "themes")
    roots.append(Path("/usr/share/omarchy/themes"))
    return list(dict.fromkeys(roots))


def find_theme(name: str) -> Path | None:
    """The folder of an installed theme, or None. Plain folder names only, so
    a saved name can't point outside the theme folders."""
    name = (name or "").strip()
    if not name or name in {".", ".."} or "/" in name or "\\" in name or name.startswith("."):
        return None
    for root in theme_roots():
        if (root / name / "colors.toml").is_file():
            return root / name
    return None


def theme_names() -> list[str]:
    return sorted({d.name for root in theme_roots() if root.is_dir()
                   for d in root.iterdir() if (d / "colors.toml").is_file()})
