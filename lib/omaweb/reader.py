"""OmaWeb's reader engine: Dark Reader's page engine, run by OmaWeb's extension.

Catppuccin's userstyles only cover the sites they were written for. For every
other page OmaWeb can run Dark Reader's dynamic engine itself. Dark Reader
publishes that engine as an MIT-licensed library (the ``darkreader`` package
on npm), the same code its extension runs. OmaWeb keeps a copy of it, and of
Dark Reader's per-site fixes list, and updates both the way the Catppuccin
bundle is updated: at install, and at most once a week after
``omarchy update``.

The engine gets the live theme's colours (the same mapping the Dark Reader
settings export uses), so a theme switch repaints these pages too, with no
settings import.

Two engines, two switches (config ``engines``):

* ``styles``: the Catppuccin userstyles. On by default.
* ``reader``: Dark Reader's engine on pages no enabled style covers.
  ``auto`` (the default) runs it unless the Dark Reader extension itself is
  installed in a browser profile, so the two never paint the same page.

Sites kept unthemed (``omaweb darkreader unthemed``) and Omarchy's hard
exclusions are skipped by both.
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

from . import config, darkreader, exclusions, util

REGISTRY_URL = "https://registry.npmjs.org/darkreader/latest"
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
        latest = json.loads(_get(REGISTRY_URL).decode("utf-8"))
        ver = str(latest.get("version") or "")
        dist = latest.get("dist") or {}
        if ver and (ver != info.get("version") or not available()):
            tarball = _get(str(dist.get("tarball")), timeout=120)
            _check_integrity(tarball, str(dist.get("integrity") or ""))
            for name, data in _unpack(tarball).items():
                util.atomic_write(root() / name, data)
            info.update({"version": ver, "integrity": dist.get("integrity"),
                         "license": latest.get("license") or "MIT"})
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
    return {"styles": styles, "reader": reader and available(),
            "readerSetting": reader_setting, "readerAvailable": available()}


# --------------------------------------------------------------------------- theme

def theme(index: dict[str, Any]) -> dict[str, Any]:
    """The engine's theme: the colours the Dark Reader export uses."""
    scheme = darkreader._scheme(index.get("theme") or {})  # noqa: SLF001
    mode = scheme.pop("mode")
    return {"mode": mode, "engine": "dynamicTheme", "styleSystemControls": mode == 1,
            **{k: v for k, v in scheme.items() if v}}


def skip_patterns(cfg: dict[str, Any] | None = None) -> list[str]:
    """Sites the reader leaves alone: the user's unthemed list and Omarchy's."""
    return sorted({*darkreader.user_patterns(cfg if cfg is not None else config.load()),
                   *exclusions.disabled_patterns()})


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

