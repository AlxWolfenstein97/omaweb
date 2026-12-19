"""Map an Omarchy ``colors.toml`` onto the Catppuccin role names.

Catppuccin userstyles ask LESS for a palette map with 26 named roles per
flavor.  Omarchy themes expose a smaller, semantic palette.  We synthesize the
missing shades so every style compiles, and we deliberately point the Catppuccin
``mauve`` role at the theme accent (``@accentColor: mauve`` in every style), so
the user's accent follows the desktop instead of Catppuccin's stock purple.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from . import config, util


AUTO = "auto"


ROLE_NAMES = (
    "rosewater", "flamingo", "pink", "mauve", "red", "maroon", "peach",
    "yellow", "green", "teal", "sky", "sapphire", "blue", "lavender",
    "text", "subtext1", "subtext0", "overlay2", "overlay1", "overlay0",
    "surface2", "surface1", "surface0", "base", "mantle", "crust",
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


def read_colors(path: Path | None = None) -> tuple[dict[str, str], str]:
    path = path or (util.theme_dir() / "colors.toml")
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


def theme_roots() -> list[Path]:
    """Where Omarchy installs themes, user copies first."""
    roots: list[Path] = []
    base = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(base).expanduser() if base else util.home() / ".config"
    roots.append(config_home / "omarchy" / "themes")
    omarchy = os.environ.get("OMARCHY_PATH")
    if omarchy:
        roots.append(Path(omarchy).expanduser() / "themes")
    roots.append(Path("/usr/share/omarchy/themes"))
    seen: set[str] = set()
    out: list[Path] = []
    for root in roots:
        key = str(root)
        if key not in seen:
            seen.add(key)
            out.append(root)
    return out


def find_theme(name: str) -> Path | None:
    """Return the directory of an installed theme, or ``None``.

    Names are plain directory names: anything with a path separator or a
    leading dot is rejected so a config value cannot escape the theme roots.
    """
    name = (name or "").strip()
    if not name or name in {".", ".."} or "/" in name or "\\" in name:
        return None
    env = os.environ.get("OMAWEB_THEME_DIR")
    if env:
        candidate = Path(env).expanduser()
        if candidate.name == name and (candidate / "colors.toml").is_file():
            return candidate
    for root in theme_roots():
        candidate = root / name
        if (candidate / "colors.toml").is_file():
            return candidate
    return None


def available_themes() -> list[str]:
    names: set[str] = set()
    for root in theme_roots():
        try:
            entries = list(root.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.is_dir() and (entry / "colors.toml").is_file():
                names.add(entry.name)
    return sorted(names)


def resolve_theme(name: str | None = None) -> dict[str, Any]:
    """Resolve the theme OmaWeb should paint with.

    ``auto`` follows the theme Omarchy has applied to the desktop.  A pinned
    name renders the same userstyles in a different installed theme
    (Chroma-style mixing).  A pin that no longer exists falls back to ``auto``
    instead of breaking the build; ``missing`` says so.
    """
    requested = (name or str(config.load().get("theme") or AUTO)).strip() or AUTO
    desktop = util.theme_name()
    missing = False
    if requested == AUTO:
        path = util.theme_dir()
        display = desktop
    else:
        found = find_theme(requested)
        if found is None:
            missing = True
            path = util.theme_dir()
            display = desktop
        else:
            path = found
            display = requested

    colors, text = read_colors(path / "colors.toml")
    mode = theme_mode(colors)
    roles = roles_for(colors, mode)
    return {
        "name": display,
        "requested": requested,
        "auto": requested == AUTO,
        "missing": missing,
        "desktop": desktop,
        "dir": str(path),
        "path": str(path / "colors.toml"),
        "mode": mode,
        "colors": colors,
        "roles": roles,
        "source": text,
    }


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
        if all(util.norm_hex(theme.get(key) or "", "") == flavor[role] for key, role in FLAVOR_KEYS):
            return name
    return None


def _pick(theme: dict[str, str], *keys: str, default: str = "#000000") -> str:
    for key in keys:
        value = theme.get(key)
        if value:
            return util.norm_hex(value, default)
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
    selection = _pick(theme, "selection", "lighter_background", default=util.blend(base, mantle))

    accent = _pick(theme, "accent", "blue", default="#89b4fa")
    red = _pick(theme, "red", default="#f38ba8")
    yellow = _pick(theme, "yellow", default="#f9e2af")
    green = _pick(theme, "green", default="#a6e3a1")
    cyan = _pick(theme, "cyan", "teal", default="#94e2d5")
    blue = _pick(theme, "blue", "accent", default=accent)
    magenta = _pick(theme, "magenta", "pink", default="#f5c2e7")
    orange = _pick(theme, "orange", "yellow", default=yellow)

    lighter = _pick(theme, "lighter_background", default=util.blend(base, selection, 0.45))
    over0 = _pick(theme, "dark_foreground", "muted", default=util.blend(sub1, muted, 0.5))

    # Slots Omarchy has map straight across, as in OmaOBS: surface0..2 are
    # lighter_background, selection and muted, overlay0 is dark_foreground.
    # Catppuccin's text ramp is linear between subtext1 and overlay0 (in every
    # flavor), so subtext0, overlay2 and overlay1 are its quarter points. The
    # accents Omarchy lacks are the two-color blends closest to Catppuccin's
    # Mocha and Latte together (tests/catppuccin_parity.py). Deterministic, so
    # the same colors.toml always produces the same CSS.
    surface0 = lighter if lighter != base else util.blend(base, selection, 0.45)
    surface1 = selection if selection != base else util.blend(base, mantle, 0.5)
    surface2 = muted
    # Light themes, as in OmaOBS: Catppuccin's ladder runs away from base in
    # every flavor, and Omarchy's light lighter_background sits past base's
    # far side (Latte's is Catppuccin's crust). There selection is surface0,
    # muted surface2, and surface1 the step between them, as in Latte itself.
    if mode == "light" and selection != base:
        surface0 = selection
        surface1 = util.blend(selection, muted, 0.5)

    roles = {
        "rosewater": util.blend(magenta, yellow, 0.45),
        "flamingo": util.blend(magenta, yellow, 0.45),
        "pink": magenta,
        "mauve": accent,
        "red": red,
        "maroon": util.blend(red, magenta, 0.3),
        "peach": orange,
        "yellow": yellow,
        "green": green,
        "teal": cyan,
        "sky": util.blend(cyan, blue, 0.35),
        "sapphire": util.blend(blue, cyan, 0.45),
        "blue": blue,
        "lavender": util.blend(blue, magenta, 0.35),
        "text": text,
        "subtext1": sub1,
        "subtext0": util.blend(sub1, over0, 0.25),
        "overlay2": util.blend(sub1, over0, 0.5),
        "overlay1": util.blend(sub1, over0, 0.75),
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


def palette_less(roles: dict[str, str], mode: str, chains: dict[str, str] | None = None) -> str:
    """LESS declarations that override the Catppuccin palette for every flavor,
    and with ``chains`` (filters.for_roles) its icon filters as well."""
    flavor = "latte" if mode == "light" else "mocha"

    def table(name: str, values: dict[str, str]) -> str:
        entries = " ".join(f"@{role}: {values[role]};" for role in ROLE_NAMES)
        return (f"@{name}: {{\n"
                + "".join(f"  @{f}: {{ {entries} }};\n" for f in ("latte", "frappe", "macchiato", "mocha"))
                + "};\n")

    out = (
        f"@lightFlavor: {flavor};\n"
        f"@darkFlavor: {flavor};\n"
        "@accentColor: mauve;\n"
        + table("catppuccin", roles)
    )
    if chains and all(chains.get(role) for role in ROLE_NAMES):
        out += table("catppuccin-filters", chains)
    return out
