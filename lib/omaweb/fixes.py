"""OmaWeb fixes: small per-site CSS from the omaweb-fixes repository.

Some sites break the Catppuccin styles (YouTube moved its palette to new
variable names), and some reader pages need a nudge. Fixes fill those gaps.
They live in their own repository, github.com/AlxWolfenstein97/omaweb-fixes,
so a new or updated fix is data OmaWeb downloads, like the Catppuccin bundle,
not a change to this plugin.

A fix is plain CSS that only recolors, written against role variables
(``var(--omaweb-surface0)``, ``var(--omaweb-accent)``, ...) instead of
colors, so one fix works in every theme. OmaWeb defines those variables from
the current theme next to the fix. Every fix passes the same baseline as in
that repository before it's used (``problems``): nothing that loads a file,
runs code or hides either behind an escape. A fix that fails is skipped.

A fix's header says where it applies and on which engine's pages:
``styles`` (on top of a Catppuccin style, and the remap), ``remap`` (the
remap only), ``reader`` (with Dark Reader's engine) or ``any``. A fix may
also say ``@remap on`` (the remap paints its pages, where it measured better
than the reader) or ``@remap off`` (never; the reader does), and
``@styles off``: the Catppuccin styles stay off its pages, for a page a style
claims but wasn't written for.
"""

from __future__ import annotations

import io
import re
import tarfile
from pathlib import Path
from typing import Any

from . import util

REPO = "AlxWolfenstein97/omaweb-fixes"
TARBALL_URL = f"https://codeload.github.com/{REPO}/tar.gz/refs/heads/main"

MAX_BYTES = 256 * 1024
ENGINES = {"styles", "remap", "reader", "any"}
MATCH_TYPES = {"domain", "prefix", "url", "regexp"}
FORBIDDEN = [
    (re.compile(r"url\s*\(", re.I), "url()"),
    (re.compile(r"image-set\s*\(", re.I), "image-set()"),
    (re.compile(r"@import", re.I), "@import"),
    (re.compile(r"@font-face", re.I), "@font-face"),
    (re.compile(r"expression\s*\(", re.I), "expression()"),
    (re.compile(r"behavior\s*:", re.I), "behavior"),
    (re.compile(r"-moz-binding", re.I), "-moz-binding"),
    (re.compile(r"javascript:", re.I), "javascript:"),
    (re.compile(r"\\"), "backslash escape"),
]
_HEADER = re.compile(r"^/\* ==OmaWebFix==\n(.*?)\n==/OmaWebFix== \*/\n", re.S)
_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


# --------------------------------------------------------------------------- paths

def root() -> Path:
    return util.share_dir() / "fixes"


def meta_path() -> Path:
    return root() / "meta.json"


def meta() -> dict[str, Any]:
    return util.read_json(meta_path(), {}) or {}


# --------------------------------------------------------------------------- checks

def parse_header(text: str) -> dict[str, Any] | None:
    m = _HEADER.match(text)
    if not m:
        return None
    info: dict[str, Any] = {"match": []}
    for line in m.group(1).splitlines():
        key, _, value = line.strip().partition(" ")
        if key == "@match":
            kind, _, pattern = value.strip().partition(" ")
            info["match"].append({"type": kind, "value": pattern.strip()})
        elif key.startswith("@"):
            info[key[1:]] = value.strip()
    return info


def problems(text: str) -> list[str]:
    """Why a fix can't be used; empty when it's fine. Same as the repo's check."""
    found = []
    if len(text.encode("utf-8")) > MAX_BYTES:
        found.append("larger than 256 KiB")
    info = parse_header(text)
    if info is None:
        return found + ["missing the ==OmaWebFix== header"]
    if not info.get("name"):
        found.append("no @name")
    if not info["match"]:
        found.append("no @match")
    for match in info["match"]:
        if match["type"] not in MATCH_TYPES or not match["value"]:
            found.append(f"bad @match {match}")
    if info.get("engine", "styles") not in ENGINES:
        found.append(f"bad @engine {info.get('engine')}")
    if info.get("remap", "on") not in ("on", "off"):
        found.append(f"bad @remap {info.get('remap')}")
    if info.get("styles", "on") not in ("on", "off"):
        found.append(f"bad @styles {info.get('styles')}")
    for pattern, label in FORBIDDEN:
        if pattern.search(text):
            found.append(f"uses {label}")
    if text.count("{") != text.count("}"):
        found.append("unbalanced braces")
    return found


# --------------------------------------------------------------------------- fetch

def _unpack(tarball: bytes) -> dict[str, str]:
    """fixes/<name>.css from the repository tarball, and nothing else."""
    found: dict[str, str] = {}
    with tarfile.open(fileobj=io.BytesIO(tarball), mode="r:gz") as tar:
        for member in tar.getmembers():
            parts = member.name.split("/")
            if (len(parts) == 3 and parts[1] == "fixes" and parts[2].endswith(".css")
                    and member.isfile() and _NAME.match(parts[2][:-4])):
                handle = tar.extractfile(member)
                if handle:
                    found[parts[2][:-4]] = handle.read(MAX_BYTES + 1).decode("utf-8", "replace")
    return found


def install(files: dict[str, str]) -> dict[str, Any]:
    """Keep the fixes that pass the checks; drop ones no longer published."""
    root().mkdir(parents=True, exist_ok=True)
    kept, refused = [], {}
    for name, text in sorted(files.items()):
        issues = problems(text)
        if issues:
            refused[name] = issues
            continue
        path = root() / f"{name}.css"
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            util.atomic_write(path, text)
        kept.append(name)
    for stale in root().glob("*.css"):
        if stale.stem not in kept:
            stale.unlink()
    return {"kept": kept, "refused": refused}


def fetch(*, quiet: bool = False) -> dict[str, Any]:
    """Download the fixes when the repository changed (conditional request)."""
    from . import bundle

    info = meta()
    result: dict[str, Any] = {"changed": False, "error": None}
    tmp = root() / "fixes.tar.gz"
    try:
        got = bundle.download(TARBALL_URL, tmp,
                              etag=info.get("etag") if any(root().glob("*.css")) else None)
        if got.get("downloaded"):
            outcome = install(_unpack(tmp.read_bytes()))
            info.update({"etag": got.get("etag"), "kept": outcome["kept"],
                         "refused": outcome["refused"]})
            result.update(outcome, changed=True)
        info["checked_at"] = util.now()
        util.write_json(meta_path(), info)
    except Exception as exc:  # noqa: BLE001 - keep the last good fixes
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        tmp.unlink(missing_ok=True)
    if not quiet:
        if result["error"]:
            print(f"omaweb: could not fetch fixes ({result['error']}); keeping the last ones")
        else:
            print(f"omaweb: {len(info.get('kept') or [])} fix(es)"
                  + (" (updated)" if result["changed"] else ", unchanged"))
            for name, issues in (info.get("refused") or {}).items():
                print(f"omaweb: refused fix {name}: {'; '.join(issues)}")
    return result


# --------------------------------------------------------------------------- use

def load() -> list[dict[str, Any]]:
    """The installed fixes, checked again on the way in."""
    out = []
    for path in sorted(root().glob("*.css")) if root().is_dir() else []:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if problems(text):
            continue
        info = parse_header(text) or {}
        out.append({"id": path.stem, "name": info.get("name") or path.stem,
                    "engine": info.get("engine", "styles"), "match": info["match"],
                    "remap": info.get("remap"),
                    "styles": info.get("styles"),
                    "css": text})
    return out


def roles_css(roles: dict[str, str]) -> str:
    """The theme's roles as --omaweb-* variables, accent included."""
    pairs = {**roles, "accent": roles.get("mauve", "")}
    body = ";".join(f"--omaweb-{k}:{v}" for k, v in sorted(pairs.items()) if v)
    return f":root{{{body}}}\n"


def matches(url: str, rules: list[dict[str, Any]]) -> bool:
    """Stylus' rules, as the extension applies them to styles."""
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or "").lower()
    for rule in rules:
        kind, value = rule.get("type"), str(rule.get("value") or "")
        if kind == "domain":
            v = value.lower().removeprefix("*.")
            if host == v or host.endswith("." + v):
                return True
        elif kind == "prefix" and url.startswith(value):
            return True
        elif kind == "url" and url.split("#")[0] == value:
            return True
        elif kind == "regexp":
            try:
                if re.fullmatch(value, url):
                    return True
            except re.error:
                pass
    return False
