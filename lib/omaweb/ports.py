"""Ports: finished Catppuccin themes another plugin builds for a site.

A port is a CSS file in ``~/.local/share/omaweb/ports/`` with a header:

    /* ==OmaWebPort==
    @name Discord
    @match regexp https://(canary\\.|ptb\\.)?discord\\.com/(channels|app)(/.*)?$
    ==/OmaWebPort== */

The plugin that owns it rebuilds it in the current theme's colors (on a theme
switch, say) and OmaWeb serves it as one more style: its pages get it in
place of the reader, and the style's own fixes apply on top. OmaWeb compiles
nothing here and never writes the folder; a port is on unless the user turns
``port:<name>`` off like any style. A plugin removing its port removes the
file.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import fixes, util

_HEADER = re.compile(r"\A\s*/\*\s*==OmaWebPort==(.*?)==/OmaWebPort==\s*\*/", re.S)
MAX_BYTES = 4 * 1024 * 1024


def root() -> Path:
    return util.share_dir() / "ports"


def parse_header(text: str) -> dict[str, Any] | None:
    m = _HEADER.match(text)
    if not m:
        return None
    info: dict[str, Any] = {"match": []}
    for line in m.group(1).splitlines():
        key, _, value = line.strip().partition(" ")
        if key == "@match":
            kind, _, pattern = value.strip().partition(" ")
            if kind in fixes.MATCH_TYPES and pattern.strip():
                info["match"].append({"type": kind, "value": pattern.strip()})
        elif key.startswith("@"):
            info[key[1:]] = value.strip()
    return info


def load() -> list[dict[str, Any]]:
    """Every usable port: id, name, address rules and its file."""
    out = []
    for path in sorted(root().glob("*.css")) if root().is_dir() else []:
        try:
            if path.stat().st_size > MAX_BYTES:
                continue
            with path.open(encoding="utf-8") as fh:
                head = fh.read(4096)
        except OSError:
            continue
        info = parse_header(head)
        if not info or not info["match"]:
            continue
        out.append({"id": f"port:{path.stem}", "name": info.get("name") or path.stem,
                    "match": info["match"], "path": path})
    return out


def stamp() -> float:
    """The newest change in the folder: a port added, rebuilt or removed."""
    newest = 0.0
    folder = root()
    for path in [folder, *folder.glob("*.css")] if folder.is_dir() else []:
        try:
            newest = max(newest, path.stat().st_mtime)
        except OSError:
            continue
    return newest


def css(port_id: str) -> str:
    for port in load():
        if port["id"] == port_id:
            try:
                return port["path"].read_text(encoding="utf-8")
            except OSError:
                return ""
    return ""
