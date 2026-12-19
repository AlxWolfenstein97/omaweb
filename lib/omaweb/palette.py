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
from .roles import (  # noqa: F401  (re-exported: the recipe lives in roles.py)
    CATPPUCCIN, FLAVOR_FILLS, FLAVOR_KEYS, ROLE_NAMES, _parse_simple_toml, _pick,
    catppuccin_flavor, roles_for, theme_mode,
)
from . import roles as _roles


AUTO = "auto"


def read_colors(path: Path | None = None) -> tuple[dict[str, str], str]:
    return _roles.read_colors(path or (util.theme_dir() / "colors.toml"))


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
