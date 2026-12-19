"""Native messaging host for the OmaWeb extension.

Chromium-family browsers start this when the extension connects. It speaks the
native messaging protocol on stdin/stdout (a 4-byte native-endian length, then
UTF-8 JSON) and does three things:

  - sends the style index: every enabled block's CSS file and URL rules,
    which engines are on, and the reader engine's theme colors
  - answers CSS requests for files in that index, nothing else
  - answers reader requests: whether Dark Reader's engine, or the variables
    remap, may paint a URL (not a site kept unthemed) and Dark Reader's fix
  - watches index.json and config.json and sends the new index after every
    rebuild or setting change (theme switch, enable/disable, engine
    switches), which makes the extension repaint open tabs

It reads only OmaWeb's own generated data and never writes anything.
"""

from __future__ import annotations

import json
import os
import struct
import sys
import threading
import time
from pathlib import Path
from typing import Any

from . import build, config, fixes, ports, reader, util

# Chrome caps a single host → extension message at 1 MiB.
CHUNK = 256 * 1024  # characters; JSON escaping can grow them
_out_lock = threading.Lock()


def send(message: dict[str, Any]) -> None:
    data = json.dumps(message, separators=(",", ":")).encode("utf-8")
    with _out_lock:
        sys.stdout.buffer.write(struct.pack("=I", len(data)) + data)
        sys.stdout.buffer.flush()


def receive() -> dict[str, Any] | None:
    head = sys.stdin.buffer.read(4)
    if len(head) < 4:
        return None
    (size,) = struct.unpack("=I", head)
    body = sys.stdin.buffer.read(size)
    try:
        value = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


# Catppuccin styles for browser add-ons, not sites: they color the add-on's
# own markers on pages they don't otherwise touch. They ride along where a
# real style paints, but don't make a page "styled": Dark Reader paints the
# rest at once instead of after the style check fails.
OVERLAY_STYLES = {"shinigami-eyes", "indie-wiki-buddy"}


class Index:
    def __init__(self) -> None:
        self.path = util.index_path()
        self.config_path = util.config_path()
        self.mtime = (0.0, 0.0, 0.0, 0.0)
        self.gen = ""
        self.root: Path | None = None
        self.blocks: list[dict[str, Any]] = []
        self.files: set[str] = set()

    def stamp(self) -> tuple[float, float, float, float]:
        def one(path: Path) -> float:
            try:
                return path.stat().st_mtime
            except OSError:
                return 0.0
        return (one(self.path), one(self.config_path), one(fixes.meta_path()), ports.stamp())

    def load(self) -> None:
        self.mtime = self.stamp()
        data = util.read_json(self.path, {}) or {}
        cfg = config.load()
        self.engines = reader.engines(cfg)
        self.reader_theme = reader.theme(data)
        self.skip = reader.skip_patterns(cfg)
        roles = (data.get("theme") or {}).get("roles") or {}
        mode = (data.get("theme") or {}).get("mode") or "dark"
        chains = (data.get("theme") or {}).get("filters") or {}
        self.roles_css = fixes.roles_css(roles, mode, self.engines["modes"] == "site", chains) if roles else ""
        self.fixes = fixes.load() if self.engines["fixes"] and roles else []
        root = data.get("cssRoot")
        self.root = Path(root) if root else None
        self.gen = (f"{data.get('compileKey', '')}:{data.get('generatedAt', '')}"
                    f":{self.engines['styles']}:{self.engines['reader']}:{self.engines['remap']}"
                    f":{self.mtime[1]}:{self.mtime[2]}:{self.mtime[3]}")
        blocks = []
        for style in data.get("styles") or []:
            if not style.get("enabled"):
                continue
            for block in style.get("blocks") or []:
                rel = str(block.get("file") or "")
                rules = [
                    {"type": m.get("type"), "value": m.get("value")}
                    for m in block.get("matches") or []
                    if m.get("type") and m.get("value")
                ]
                if rel and rules:
                    block = {"file": rel, "matches": rules}
                    if style.get("id") in OVERLAY_STYLES:
                        block["overlay"] = True
                    blocks.append(block)
        # Ports: finished themes other plugins build for a site, served as
        # styles (ahead of the bundle's, so they win where both match).
        port_blocks = [{"file": p["id"], "matches": p["match"], "port": True}
                       for p in ports.load() if config.is_enabled(cfg, p["id"])]
        blocks = port_blocks + blocks
        self.blocks = blocks if self.engines["styles"] else []
        # Fixes for styled pages go last, after every style; the extension
        # only uses them on pages a style paints.
        if self.blocks:
            self.blocks += [{"file": f"fix:{fix['id']}", "matches": fix["match"], "fix": True}
                            for fix in self.fixes if fix["engine"] in ("styles", "any")]
        self.files = {b["file"] for b in self.blocks}

    def message(self) -> dict[str, Any]:
        return {
            "type": "index", "gen": self.gen, "blocks": self.blocks,
            "engines": {"styles": self.engines["styles"], "reader": self.engines["reader"],
                        "remap": self.engines["remap"] and bool(self.roles_css)},
            "readerTheme": self.reader_theme,
            # The remap writes var(--omaweb-<role>); these define them.
            "rolesCss": self.roles_css,
            # Pages a fix keeps the Catppuccin styles off (@styles off): a
            # style that claims a page it wasn't written for. And the pages
            # a fix hands to the reader (@reader on), while the reader is on:
            # a style that paints only part of its site.
            "styleSkip": [f["match"] for f in self.fixes
                          if f.get("styles") == "off" or (f.get("reader") == "on" and self.engines["reader"])],
        }

    def reader_for(self, url: str) -> dict[str, Any]:
        """May the reader (or the remap) paint this URL, and with which Dark
        Reader fix. Sites kept unthemed get neither."""
        if not url.startswith(("http:", "https:", "file:")):
            return {"paint": False, "remap": False}
        if any(reader.url_matches(url, pattern) for pattern in self.skip):
            return {"paint": False, "remap": False}
        # A fix that keeps the reader off (@reader off) keeps the site as
        # the user's unthemed list does: a site with its own themes.
        if any(f.get("reader") == "off" and fixes.matches(url, f["match"]) for f in self.fixes):
            return {"paint": False, "remap": False}
        mode = self.engines["remap"]
        said = {f["remap"] for f in self.fixes if f["remap"] and fixes.matches(url, f["match"])}
        remap = bool(self.roles_css) and "off" not in said and (
            mode is True or (mode == "sites" and "on" in said))
        # The remap paints in role colors like a style does, so the fixes
        # written for styled pages (cookie banners and such) apply there too.
        # A fix that turns the remap on for its site vouches for it: the
        # remap runs there even when the page has few plain color variables
        # (LuCI builds nearly all of its colors with calc()), and the fix
        # pins what the remap can't read.
        forced = remap and "on" in said
        remap_css = "\n".join(f["css"] for f in self.fixes
                               if f["engine"] in ("styles", "remap", "any")
                               and fixes.matches(url, f["match"])) if remap else ""
        if not self.engines["reader"]:
            return {"paint": False, "remap": remap, "remapCss": remap_css, "remapForced": forced}
        fix = reader.fix_for(url)
        mine = [f for f in self.fixes
                if f["engine"] in ("reader", "any") and fixes.matches(url, f["match"])]
        extra = [f["css"] for f in mine]
        if extra:
            fix = dict(fix or {})
            fix["css"] = "\n".join([fix.get("css") or "", self.roles_css, *extra]).strip()
        # The canvas hook recolors those canvases as they're drawn; Dark
        # Reader inverting them as well would undo it.
        canvas = any(f.get("canvas") == "on" for f in mine)
        if canvas and fix and fix.get("invert"):
            fix = dict(fix)
            fix["invert"] = [s for s in fix["invert"] if "canvas" not in s.lower()]
        return {"paint": True, "remap": remap, "remapCss": remap_css, "remapForced": forced,
                "fix": fix, "canvas": canvas}

    def css(self, rel: str) -> str:
        if rel not in self.files:
            return ""
        if rel.startswith("port:"):
            return ports.css(rel)
        if rel.startswith("fix:"):
            fix = next((f for f in self.fixes if f"fix:{f['id']}" == rel), None)
            return self.roles_css + fix["css"] if fix else ""
        if self.root is None:
            return ""
        path = (self.root / rel).resolve()
        if self.root.resolve() not in path.parents:
            return ""
        if not path.exists():
            # A build made on a theme switch: this style compiles now, once.
            try:
                build.compile_one(self.root, rel)
            except Exception:  # noqa: BLE001 - no CSS is the safe answer
                return ""
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return ""


def code_stamp() -> float:
    """The newest change to OmaWeb's own code on disk."""
    newest = 0.0
    for path in Path(__file__).parent.glob("*.py"):
        try:
            newest = max(newest, path.stat().st_mtime)
        except OSError:
            continue
    return newest


def watch(index: Index, lock: threading.Lock) -> None:
    # A quarter second: the index is written at the end of a theme switch,
    # and the tabs repaint once this sees it. Three stat() calls a tick.
    # Every two seconds it also looks at its own code: after an OmaWeb update
    # it exits, and the extension starts the new host within five seconds
    # (before, the old code ran until the browser was restarted).
    started = code_stamp()
    tick = 0
    while True:
        time.sleep(0.25)
        build.lazy_idle()
        tick += 1
        if tick % 8 == 0 and code_stamp() != started:
            build.lazy_idle(0)
            os._exit(0)
        stamp = index.stamp()
        if any(stamp) and stamp != index.mtime:
            time.sleep(0.05)  # let an in-progress rewrite land
            with lock:
                index.load()
                message = index.message()
            send(message)


def main() -> int:
    index = Index()
    lock = threading.Lock()
    with lock:
        index.load()
        send(index.message())
    threading.Thread(target=watch, args=(index, lock), daemon=True).start()
    while True:
        msg = receive()
        if msg is None:
            return 0
        if msg.get("type") == "css":
            with lock:
                css = index.css(str(msg.get("file") or ""))
            parts = [css[i:i + CHUNK] for i in range(0, len(css), CHUNK)] or [""]
            for n, part in enumerate(parts):
                send({"type": "css", "id": msg.get("id"), "css": part, "last": n == len(parts) - 1})
        elif msg.get("type") == "reader":
            with lock:
                answer = index.reader_for(str(msg.get("url") or ""))
            send({"type": "reader", "id": msg.get("id"), **answer})
