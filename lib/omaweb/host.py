"""Native messaging host for the OmaWeb extension.

Chromium-family browsers start this when the extension connects. It speaks the
native messaging protocol on stdin/stdout (a 4-byte native-endian length, then
UTF-8 JSON) and does three things:

  - sends the style index: every enabled block's CSS file and URL rules
  - answers CSS requests for files in that index, nothing else
  - watches index.json and sends the new index after every rebuild (theme
    switch, enable/disable), which makes the extension repaint open tabs

It reads only OmaWeb's own generated data and never writes anything.
"""

from __future__ import annotations

import json
import struct
import sys
import threading
import time
from pathlib import Path
from typing import Any

from . import util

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


class Index:
    def __init__(self) -> None:
        self.path = util.index_path()
        self.mtime = 0.0
        self.gen = ""
        self.root: Path | None = None
        self.blocks: list[dict[str, Any]] = []
        self.files: set[str] = set()

    def stamp(self) -> float:
        try:
            return self.path.stat().st_mtime
        except OSError:
            return 0.0

    def load(self) -> None:
        self.mtime = self.stamp()
        data = util.read_json(self.path, {}) or {}
        root = data.get("cssRoot")
        self.root = Path(root) if root else None
        self.gen = f"{data.get('compileKey', '')}:{data.get('generatedAt', '')}"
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
                    blocks.append({"file": rel, "matches": rules})
        self.blocks = blocks
        self.files = {b["file"] for b in blocks}

    def message(self) -> dict[str, Any]:
        return {"type": "index", "gen": self.gen, "blocks": self.blocks}

    def css(self, rel: str) -> str:
        if rel not in self.files or self.root is None:
            return ""
        path = (self.root / rel).resolve()
        if self.root.resolve() not in path.parents:
            return ""
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return ""


def watch(index: Index, lock: threading.Lock) -> None:
    while True:
        time.sleep(1.0)
        stamp = index.stamp()
        if stamp and stamp != index.mtime:
            time.sleep(0.2)  # let an in-progress rewrite land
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
