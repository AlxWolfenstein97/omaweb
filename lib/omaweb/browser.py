"""Chromium- and Firefox-family browser detection."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from . import util


BINARIES = {
    "chromium": ("chromium", "chromium-browser"),
    "chrome": ("google-chrome-stable", "google-chrome"),
    "brave": ("brave", "brave-browser"),
    "brave-origin": ("brave-origin",),
    "edge": ("microsoft-edge-stable", "microsoft-edge"),
    "vivaldi": ("vivaldi", "vivaldi-stable"),
}

# Firefox-family browsers cannot load an unsigned helper extension, so they are
# detected only to tell the user why OmaWeb does not theme them.
FIREFOX_BINARIES = {
    "firefox": ("firefox", "firefox-esr"),
    "zen": ("zen", "zen-browser"),
    "librewolf": ("librewolf",),
}

# Desktop-entry fragments, longest first so brave-origin is not read as brave.
DESKTOP_KEYS = (
    ("brave-origin", "brave-origin"),
    ("brave", "brave"),
    ("google-chrome", "chrome"),
    ("chromium", "chromium"),
    ("microsoft-edge", "edge"),
    ("vivaldi", "vivaldi"),
    ("firefox", "firefox"),
    ("zen", "zen"),
    ("librewolf", "librewolf"),
)


def flags_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    return Path(base).expanduser() if base else util.home() / ".config"


def detect() -> list[str]:
    found: list[str] = []
    for browser, binaries in BINARIES.items():
        if any(util.which(b) for b in binaries):
            found.append(browser)
    return found


def detect_firefox() -> list[str]:
    return [browser for browser, binaries in FIREFOX_BINARIES.items()
            if any(util.which(b) for b in binaries)]


def default_browser() -> str | None:
    """The desktop entry id of the default browser, as Omarchy resolves it."""
    for cmd in (["omarchy-cmd-default-browser"],
                ["xdg-settings", "get", "default-web-browser"]):
        if not util.which(cmd[0]):
            continue
        try:
            proc = util.run(cmd, timeout=10)
        except Exception:  # noqa: BLE001
            continue
        entry = (proc.stdout or "").strip()
        if proc.returncode == 0 and entry:
            return entry
    return None


def desktop_key(entry: str | None) -> str | None:
    value = (entry or "").lower()
    for fragment, key in DESKTOP_KEYS:
        if fragment in value:
            return key
    return None


def is_firefox(key: str | None) -> bool:
    return key in FIREFOX_BINARIES


def detect_report() -> dict[str, Any]:
    """What the installer needs: installed browsers and the default."""
    installed = detect()
    firefox = detect_firefox()
    entry = default_browser()
    key = desktop_key(entry)
    if key in FIREFOX_BINARIES and key not in firefox:
        firefox.append(key)
    return {
        "installed": installed,
        "firefox": firefox,
        "default": key,
        "defaultEntry": entry,
        "defaultFamily": "firefox" if is_firefox(key) else (
            "chromium" if key else None),
    }
