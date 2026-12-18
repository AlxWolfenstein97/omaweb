"""OmaWeb user configuration.

The config is intentionally small: a theme pin, explicit per-style overrides
and the sites where Dark Reader should stay off.  Defaults live in code so a
new Catppuccin style is on without rewriting anyone's file.
"""

from __future__ import annotations

import copy
from typing import Any

from . import util


DEFAULT_CONFIG: dict[str, Any] = {
    "version": 1,
    # "auto" follows the desktop theme.  Any other value is an installed
    # Omarchy theme name, used only for OmaWeb (Chroma-style mixing).
    "theme": "auto",
    "overrides": {},
    # More addresses for a Catppuccin style, for what runs on the user's own
    # machines: a style whose rule names a placeholder (openmediavault on
    # openmediavault.example.com) or a default port, on the NAS at nas.lan.
    # A host (nas.lan, 192.168.1.5) is that host and its subdomains on any
    # port, as a style's own domain rule; an http(s):// address is a prefix.
    "addresses": {},
    # Which engines paint. "styles": Catppuccin's userstyles. "reader": Dark
    # Reader's engine on pages no style covers; "auto" runs it unless the
    # Dark Reader extension is installed, so the two never fight. "fixes":
    # OmaWeb's per-site fixes from the omaweb-fixes repository. "remap": on
    # pages no style covers that keep their colors in CSS variables, point
    # each variable at a theme role instead of running Dark Reader; "auto"
    # does that only on the sites a fix opts in (and not at all when the
    # Dark Reader extension is in), "on" tries it first on every page.
    "engines": {"styles": True, "reader": "auto", "fixes": True, "remap": "auto",
                "modes": "theme", "paused": False},
    "darkreader": {
        # Where the importable copy goes: Dark Reader's file picker hides
        # dot folders, so the default is Downloads. "" keeps only the copy in
        # ~/.local/share/omaweb/darkreader.json.
        "copyTo": "~/Downloads/omaweb-darkreader.json",
        # Sites that should stay unthemed even though no OmaWeb style paints
        # them.  These are merged into the generated Dark Reader disabledFor
        # list, so the opt-out survives every settings import.
        "unthemed": [],
    },
}


DEFAULT_COPY_TO = "~/Downloads/omaweb-darkreader.json"


def default_config() -> dict[str, Any]:
    return copy.deepcopy(DEFAULT_CONFIG)


def normalize(raw: Any) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}

    theme = raw.get("theme")
    theme = theme.strip() if isinstance(theme, str) and theme.strip() else "auto"

    overrides: dict[str, bool] = {}
    for key, value in (raw.get("overrides") or {}).items():
        if isinstance(key, str) and key:
            overrides[key] = util.truthy(value)

    addresses: dict[str, list[str]] = {}
    for key, values in (raw.get("addresses") or {}).items() if isinstance(raw.get("addresses"), dict) else []:
        if isinstance(key, str) and key and isinstance(values, list):
            kept = []
            for v in values:
                v = v.strip() if isinstance(v, str) else ""
                if v and v not in kept:
                    kept.append(v)
            if kept:
                addresses[key] = kept

    dr = raw.get("darkreader")
    unthemed_raw = dr.get("unthemed") if isinstance(dr, dict) else None
    unthemed: list[str] = []
    for item in unthemed_raw or []:
        if isinstance(item, str):
            value = item.strip()
            if value and value not in unthemed:
                unthemed.append(value)

    copy_to = dr.get("copyTo") if isinstance(dr, dict) else None
    copy_to = copy_to.strip() if isinstance(copy_to, str) else DEFAULT_COPY_TO

    eng = raw.get("engines") if isinstance(raw.get("engines"), dict) else {}
    styles = util.truthy(eng.get("styles", True))
    fixes_on = util.truthy(eng.get("fixes", True))
    reader = eng.get("reader", "auto")
    reader = "auto" if reader in (None, "auto") else util.truthy(reader)
    remap = eng.get("remap", "auto")
    remap = "auto" if remap in (None, "auto") else util.truthy(remap)
    modes = eng.get("modes") if eng.get("modes") in ("theme", "site") else "theme"
    paused = util.truthy(eng.get("paused", False))

    return {
        "version": 1,
        "theme": theme,
        "overrides": overrides,
        "addresses": addresses,
        "engines": {"styles": styles, "reader": reader, "fixes": fixes_on, "remap": remap,
                    "modes": modes, "paused": paused},
        "darkreader": {"unthemed": unthemed, "copyTo": copy_to},
    }


def load(*, create: bool = False) -> dict[str, Any]:
    path = util.config_path()
    raw = util.read_json(path)
    if raw is None and create:
        cfg = default_config()
        save(cfg)
        return cfg
    return normalize(raw)


def save(cfg: dict[str, Any]) -> None:
    util.write_json(util.config_path(), normalize(cfg))


def default_enabled(style_id: str) -> bool:
    """Missing overrides are on; users opt out per style or with --all."""
    return True


def is_enabled(cfg: dict[str, Any], style_id: str) -> bool:
    overrides = cfg.get("overrides") or {}
    if style_id in overrides:
        return bool(overrides[style_id])
    return default_enabled(style_id)


def set_enabled(style_id: str, enabled: bool) -> dict[str, Any]:
    cfg = load(create=True)
    cfg.setdefault("overrides", {})[style_id] = bool(enabled)
    save(cfg)
    return cfg


def unthemed_sites(cfg: dict[str, Any]) -> list[str]:
    return list((cfg.get("darkreader") or {}).get("unthemed") or [])


def set_unthemed(pattern: str, unthemed: bool) -> dict[str, Any]:
    """Add or remove a site where Dark Reader should stay off."""
    cfg = load(create=True)
    sites = unthemed_sites(cfg)
    if unthemed:
        if pattern not in sites:
            sites.append(pattern)
    else:
        sites = [site for site in sites if site != pattern]
    cfg.setdefault("darkreader", {})["unthemed"] = sites
    save(cfg)
    return cfg


def set_engine(name: str, value: bool | str) -> dict[str, Any]:
    """Turn an engine on or off ("reader" and "remap" also take "auto")."""
    cfg = load(create=True)
    cfg.setdefault("engines", {})[name] = value
    save(cfg)
    return cfg


def address_rule(address: str) -> dict[str, str]:
    """A user's address as a style match rule: an http(s):// address is a
    prefix, anything else a host (domain rule: subdomains too, any port)."""
    address = address.strip()
    if address.startswith(("http://", "https://")):
        return {"type": "prefix", "value": address}
    return {"type": "domain", "value": address.split("/")[0].split(":")[0].lower()}


def addresses_for(cfg: dict[str, Any], style_id: str) -> list[str]:
    return list((cfg.get("addresses") or {}).get(style_id) or [])


def set_address(style_id: str, address: str, add: bool) -> dict[str, Any]:
    """Add or remove one of a style's extra addresses."""
    cfg = load(create=True)
    table = cfg.setdefault("addresses", {})
    kept = [a for a in table.get(style_id) or [] if a != address]
    if add:
        kept.append(address)
    if kept:
        table[style_id] = kept
    else:
        table.pop(style_id, None)
    save(cfg)
    return cfg
