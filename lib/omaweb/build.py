"""Compile the Catppuccin bundle for the active theme and publish it.

The compiled CSS lives in a tiny **asset extension** owned by OmaWeb:
``~/.local/share/omaweb/extension/`` is a manifest plus generated CSS, with no
permissions, no content scripts and no JavaScript.  Chromium loads it through
``chrome-extension://``; Stylus (the normal, signed store copy) injects a shim
that ``@import``s those files.

Disabled styles are written as empty files; enabled styles contain their
compiled CSS.  Rewriting the extension files is enough on a theme switch:
Chromium re-reads them on the next page load, so the shim URL never changes and
Stylus never needs a re-import.

Sites that no style covers are left to Dark Reader, which is an optional,
separate install documented in the README.
"""

from __future__ import annotations

import concurrent.futures
import datetime as _dt
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

from . import bundle, config, filters, lessc, palette, util


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _lessc_version(lessc_bin: str) -> str:
    try:
        proc = util.run([lessc_bin, "--version"], timeout=15)
        return (proc.stdout or proc.stderr or "").strip().splitlines()[0]
    except Exception:
        return "unknown"


def load_theme() -> dict[str, Any]:
    return palette.resolve_theme()


def _lib_path() -> Path:
    return util.plugin_dir() / "lib" / "vendor" / "less" / "lib" / "std" / "v1.less"


def _cache_key(theme: dict[str, Any], bundle_path: Path, lib_path: Path,
               lessc_bin: str) -> str:
    parts = [
        util.VERSION,
        theme["name"],
        theme.get("path") or "",
        theme["mode"],
        theme["source"],
        # Explicit, so a resolved palette change always invalidates the build
        # even when two themes happen to share a colors.toml byte-for-byte.
        json.dumps(theme["roles"], sort_keys=True),
        util.sha256_file(bundle_path) if bundle_path.exists() else "no-bundle",
        util.sha256_file(lib_path) if lib_path.exists() else "no-lib",
        _lessc_version(lessc_bin),
    ]
    return util.sha256_text("\n".join(parts))[:20]


# --------------------------------------------------------------------------- compile

def _run_all(styles: list[dict[str, Any]], task: Any, jobs: int, results: list[dict[str, Any]],
             errors: list[dict[str, str]], skipped: list[dict[str, str]], quiet: bool) -> None:
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        future_map = {pool.submit(task, entry): entry for entry in styles}
        for future in concurrent.futures.as_completed(future_map):
            entry = future_map[future]
            try:
                built, error = future.result()
            except Exception as exc:  # noqa: BLE001
                built, error = None, f"{type(exc).__name__}: {exc}"
            done += 1
            if built:
                results.append(built)
            elif error and error.startswith(lessc.SKIP_PREFIX):
                skipped.append({"id": entry["id"], "reason": error[len(lessc.SKIP_PREFIX):]})
            else:
                errors.append({"id": entry["id"], "error": error or "unknown error"})
            if not quiet and (done % 20 == 0 or done == len(styles)):
                print(f"omaweb: compiled {done}/{len(styles)} styles")



def _compile_catalog(styles: list[dict[str, Any]], *, theme: dict[str, Any],
                     cache: Path, lessc_bin: str, lib_path: Path, jobs: int,
                     timeout: int, quiet: bool) -> dict[str, Any]:
    cache.mkdir(parents=True, exist_ok=True)
    work = cache / "work"
    work.mkdir(parents=True, exist_ok=True)
    # The icons a style recolors with a filter follow the theme as well.
    chains = filters.for_roles(theme["roles"], theme["mode"], lib_path)
    palette_text = palette.palette_less(theme["roles"], theme["mode"], chains)

    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []

    # A few long-lived compilers rather than a lessc process per style (or,
    # where that can't run, the old way).
    batch = lessc.Batch.start(lessc_bin, jobs)

    def task(entry: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
        return lessc.build_style(
            entry, lessc=lessc_bin, lib_path=lib_path, palette_less=palette_text,
            out_root=cache, workdir=work, timeout=timeout, batch=batch,
        )

    try:
        _run_all(styles, task, jobs, results, errors, skipped, quiet)
    finally:
        if batch is not None:
            batch.close()
        lessc.save_checked()

    results.sort(key=lambda item: item["id"])
    errors.sort(key=lambda item: item["id"])
    skipped.sort(key=lambda item: item["id"])
    catalog = {
        "generatedAt": _now(),
        "theme": {"name": theme["name"], "mode": theme["mode"], "filters": chains},
        "styles": results,
        "errors": errors,
        "skipped": skipped,
    }
    util.write_json(cache / "catalog.json", catalog)
    util.atomic_write(cache / ".ok", _now() + "\n")
    return catalog


# --------------------------------------------------------------------------- extension copy

# --------------------------------------------------------------------------- apply

def apply(*, force: bool = False, no_fetch: bool = False, quiet: bool = False,
          jobs: int | None = None, timeout: int = 90) -> dict[str, Any]:
    cfg = config.load(create=True)
    theme = load_theme()
    if not theme["colors"] and not quiet:
        print(f"omaweb: no colors.toml at {util.theme_dir()} — using a neutral fallback palette")

    if not no_fetch and not util.bundle_cache().exists():
        try:
            bundle.fetch(quiet=True)
        except Exception as exc:  # noqa: BLE001
            if not util.bundle_cache().exists():
                raise
            if not quiet:
                print(f"omaweb: using cached bundle ({exc})")

    styles = bundle.load(required=True)
    lessc_bin = util.lessc_path()
    if not lessc_bin:
        raise RuntimeError(
            "lessc not found. Install it with: npm install --prefix "
            f"{util.share_dir()}/less less@4   (or run install.sh)"
        )
    lib_path = _lib_path()
    if not lib_path.exists():
        raise FileNotFoundError(f"vendored LESS library missing: {lib_path}")

    # Half the cores at most, and no more than 4: a theme switch shouldn't
    # take the whole machine, and past 4 the compilers barely gain.
    jobs = jobs or max(1, min(4, (os.cpu_count() or 2) // 2))
    compile_key = _cache_key(theme, util.bundle_cache(), lib_path, lessc_bin)
    cache = util.cache_dir() / "builds" / compile_key
    catalog_path = cache / "catalog.json"

    if (force or not (cache / ".ok").exists() or not catalog_path.exists()
            or not (cache / "s").is_dir()):
        if cache.exists() and force:
            shutil.rmtree(cache)
        if not quiet:
            print(f"omaweb: compiling {len(styles)} styles for {theme['name']} ({theme['mode']})")
        catalog = _compile_catalog(
            styles, theme=theme, cache=cache, lessc_bin=lessc_bin, lib_path=lib_path,
            jobs=jobs, timeout=timeout, quiet=quiet,
        )
    else:
        catalog = util.read_json(catalog_path, {}) or {}
        if not quiet:
            print(f"omaweb: using cached build {compile_key}")

    index_styles: list[dict[str, Any]] = []
    for item in catalog.get("styles") or []:
        entry = dict(item)
        entry["enabled"] = config.is_enabled(cfg, item["id"])
        entry["blocks"] = list(entry.get("blocks") or [])
        # The user's own addresses for the style join every block's rules.
        extra = [config.address_rule(a) for a in config.addresses_for(cfg, item["id"])]
        if extra:
            entry["blocks"] = [dict(b, matches=list(b.get("matches") or []) + extra) for b in entry["blocks"]]
        index_styles.append(entry)
    index_styles.sort(key=lambda item: item["id"])

    index = {
        "version": 2,
        "omaweb": util.VERSION,
        "generatedAt": _now(),
        "theme": {
            "name": theme["name"],
            "mode": theme["mode"],
            "roles": theme["roles"],
            # Each role's icon filter, as this build's styles use them; fixes
            # get them as --omaweb-<role>-filter.
            "filters": (catalog.get("theme") or {}).get("filters") or {},
        },
        # The extension's native host serves CSS straight from this build.
        "cssRoot": str(cache),
        "build": compile_key,
        "compileKey": compile_key,
        "styles": index_styles,
        "errors": catalog.get("errors") or [],
        "skipped": catalog.get("skipped") or [],
    }
    index["counts"] = {
        "total": len(index_styles),
        "enabled": sum(1 for s in index_styles if s["enabled"]),
        "compiled": len(catalog.get("styles") or []),
        "skipped": len(index["skipped"]),
        "errors": len(index["errors"]),
    }

    # Writing the index is what the native host watches: open tabs repaint.
    util.write_json(util.index_path(), index)

    state = {
        "theme": theme["name"],
        "mode": theme["mode"],
        "build": compile_key,
        "compileKey": compile_key,
        "generatedAt": index["generatedAt"],
        "counts": index["counts"],
        "errors": index["errors"],
        "skipped": index["skipped"],
    }
    util.write_json(util.state_dir() / "state.json", state)

    if not quiet:
        counts = index["counts"]
        summary = (f"omaweb: {counts['enabled']}/{counts['total']} styles enabled, "
                   f"{counts['errors']} compile errors")
        if counts.get("skipped"):
            summary += f", {counts['skipped']} skipped"
        print(summary)
        if counts["errors"]:
            for err in index["errors"][:8]:
                print(f"omaweb:   {err['id']}: {err['error'].splitlines()[0][:180]}")
    return index


def load_index(*, build_if_missing: bool = True) -> dict[str, Any]:
    path = util.index_path()
    index = util.read_json(path)
    if not isinstance(index, dict):
        if not build_if_missing:
            raise RuntimeError(f"no generated index at {path}; run: omaweb apply")
        index = apply(quiet=True)
    return index


# --------------------------------------------------------------------------- matching

def match_url(index: dict[str, Any], url: str, *, enabled_only: bool = True) -> list[str]:
    """Python mirror of Stylus' section matcher (used by ``omaweb match``)."""
    from urllib.parse import urlparse

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    out: list[str] = []
    for style in index.get("styles") or []:
        if enabled_only and not style.get("enabled"):
            continue
        matched = False
        for block in style.get("blocks") or []:
            for m in block.get("matches") or []:
                kind = m.get("type")
                value = str(m.get("value") or "")
                if kind == "domain":
                    v = value.lower().lstrip("*.")
                    if host == v or host.endswith("." + v):
                        matched = True
                elif kind == "prefix":
                    if url.startswith(value):
                        matched = True
                elif kind == "url":
                    if url == value:
                        matched = True
                elif kind == "regexp":
                    try:
                        if re.search(value, url):
                            matched = True
                    except re.error:
                        pass
                if matched:
                    break
            if matched:
                break
        if matched:
            out.append(style["id"])
    return out
