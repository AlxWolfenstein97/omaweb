"""Command line interface for OmaWeb."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import browser, build, bundle, config, darkreader, fixes, palette, reader, scan, state, util, webext

# Where OmaWeb 1.0 kept its --load-extension asset extension; only used to
# remove that old flag and folder.
LEGACY_ASSET_DIR = util.share_dir() / "extension"


# --------------------------------------------------------------------------- helpers

def _index_or_build() -> dict:
    return build.load_index()


def _print_json(value) -> None:
    print(json.dumps(value, indent=2, sort_keys=False))


def _set_enabled(ids: list[str], enabled: bool, *, quiet: bool = False) -> int:
    if not ids:
        print("omaweb: no style ids given", file=sys.stderr)
        return 2
    cfg = config.load(create=True)
    overrides = cfg.setdefault("overrides", {})
    for style_id in ids:
        overrides[style_id] = enabled
    config.save(cfg)

    # Rewrite the extension files: a disabled style becomes an empty file, so
    # the change is live on the next page load.  The compile cache makes this
    # cheap; it does not recompile the bundle.
    build.apply(quiet=True, no_fetch=True)

    if not quiet:
        verb = "enabled" if enabled else "disabled"
        print(f"omaweb: {verb} {len(ids)} style(s) — applies on the next page load")
        index = util.read_json(util.index_path(), {}) or {}
        known = {s.get("id") for s in index.get("styles") or []}
        missing = [style_id for style_id in ids if style_id not in known]
        if missing:
            print("omaweb: note: ids not present in the current build: "
                  + ", ".join(missing))
    return 0


# --------------------------------------------------------------------------- commands

def cmd_apply(args: argparse.Namespace) -> int:
    build.apply(force=args.force, no_fetch=args.no_fetch, quiet=args.quiet,
                jobs=args.jobs, timeout=args.timeout)
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    result = bundle.fetch(force=args.force, quiet=args.quiet)
    if args.json:
        _print_json(result)
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    scan.scan(offline=args.offline, as_json=args.json, quiet=args.quiet)
    return 0


def cmd_state(args: argparse.Namespace) -> int:
    if args.action == "export":
        exported = state.export_bundle()
        if args.file == "-":
            _print_json(exported)
            return 0
        path = Path(args.file).expanduser() if args.file else util.home() / "omaweb-state.json"
        util.write_json(path, exported)
        print(f"omaweb: exported state to {path}")
        return 0

    summary = state.import_bundle(Path(args.file).expanduser(),
                                  replace=args.replace)
    if args.json:
        _print_json(summary)
        return 0
    cfg = summary.get("config")
    if cfg:
        print(f"omaweb: config imported ({cfg['overrides']} override(s), "
              f"{cfg['unthemed']} Dark Reader opt-out(s), theme {cfg['theme']})")
    if summary.get("applyError"):
        print(f"omaweb: could not re-apply the build: {summary['applyError']}",
              file=sys.stderr)
        print("omaweb: run: omaweb apply", file=sys.stderr)
    elif cfg and not summary.get("applied"):
        print("omaweb: run: omaweb apply")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    index = _index_or_build()
    styles = list(index.get("styles") or [])
    if args.enabled:
        styles = [s for s in styles if s.get("enabled")]
    elif args.disabled:
        styles = [s for s in styles if not s.get("enabled")]
    if args.json:
        _print_json(styles)
        return 0
    if not styles:
        print("omaweb: no matching styles")
        return 0
    for style in styles:
        flag = "on " if style.get("enabled") else "off"
        blocks = len(style.get("blocks") or [])
        print(f"{flag} {style['id']:<28} {blocks:>2} block(s)  {style.get('name') or ''}")
    print(f"\n{len(styles)} style(s)")
    return 0


def _all_style_ids() -> list[str]:
    index = build.load_index()
    return sorted(str(s.get("id")) for s in index.get("styles") or [] if s.get("id"))


def cmd_enable(args: argparse.Namespace) -> int:
    ids = list(args.ids)
    if args.all:
        ids = sorted(set(ids) | set(_all_style_ids()))
    return _set_enabled(ids, True, quiet=args.quiet)


def cmd_disable(args: argparse.Namespace) -> int:
    ids = list(args.ids)
    if args.all:
        ids = sorted(set(ids) | set(_all_style_ids()))
    return _set_enabled(ids, False, quiet=args.quiet)


def cmd_pause(args: argparse.Namespace) -> int:
    """Stop every engine at once, or start them again as they were."""
    paused = args.cmd == "pause"
    config.set_engine("paused", paused)
    if not args.quiet:
        print("omaweb: " + ("paused: nothing is painted; omaweb resume brings it back"
                            if paused else "painting again")
              + "; open tabs follow in a second or two")
    return 0


def cmd_reset(args: argparse.Namespace) -> int:
    cfg = config.load(create=True)
    overrides = dict(cfg.get("overrides") or {})
    unthemed = list(darkreader.user_patterns(cfg))
    if not overrides and not unthemed:
        if args.json:
            _print_json({"clearedOverrides": {}, "clearedUnthemed": [],
                         "changed": False})
        else:
            print("omaweb: nothing to reset — every style is on and no sites are excluded")
        return 0

    if args.dry_run:
        if args.json:
            _print_json({"clearedOverrides": overrides,
                         "clearedUnthemed": unthemed, "dryRun": True})
            return 0
        print(f"omaweb: would clear {len(overrides)} style override(s) and "
              f"{len(unthemed)} Dark Reader opt-out(s)")
        for style_id, enabled in sorted(overrides.items()):
            print(f"  {style_id}: {'on' if enabled else 'off'}")
        for site in unthemed:
            print(f"  {site}: unthemed")
        return 0

    if not args.yes:
        if not sys.stdin.isatty():
            print("omaweb: refusing to reset in a non-interactive shell;"
                  " pass --yes", file=sys.stderr)
            return 2
        try:
            answer = input(
                f"Clear {len(overrides)} style override(s) and "
                f"{len(unthemed)} Dark Reader opt-out(s)? [y/N] ").strip().lower()
        except EOFError:
            answer = ""
        if answer not in ("y", "yes"):
            print("omaweb: cancelled")
            return 1

    cfg["overrides"] = {}
    cfg.setdefault("darkreader", {})["unthemed"] = []
    config.save(cfg)

    try:
        build.apply(quiet=True, no_fetch=True)
        index = build.load_index()
    except Exception as exc:  # noqa: BLE001
        print(f"omaweb: cleared the config, but the rebuild failed: {exc}",
              file=sys.stderr)
        print("omaweb: run: omaweb apply", file=sys.stderr)
        return 1

    cfg = config.load()
    _, out, extra = _darkreader_write(index, cfg, args.path)
    if args.json:
        _print_json({
            "clearedOverrides": overrides,
            "clearedUnthemed": unthemed,
            "changed": True,
            "settings": str(out),
            "visible": str(extra) if extra else None,
        })
        return 0
    print(f"omaweb: cleared {len(overrides)} style override(s) and "
          f"{len(unthemed)} Dark Reader opt-out(s)")
    print("omaweb: every style is enabled again; reload open pages")
    _tell_reader(out, extra)
    return 0


def cmd_address(args: argparse.Namespace) -> int:
    """A style's extra addresses: list them, or add or remove one."""
    if args.action == "list":
        cfg = config.load()
        table = cfg.get("addresses") or {}
        if args.json:
            _print_json(table)
        elif not table:
            print("omaweb: no extra addresses; add one with: omaweb address add STYLE ADDRESS")
        else:
            for style_id, addresses in sorted(table.items()):
                print(f"{style_id}: {' '.join(addresses)}")
        return 0
    if not args.style or not args.address:
        print("omaweb: give a style and an address, e.g. omaweb address add openmediavault nas.lan",
              file=sys.stderr)
        return 2
    known = set(_all_style_ids())
    if known and args.style not in known:
        print(f"omaweb: no style called {args.style}; see: omaweb list", file=sys.stderr)
        return 2
    config.set_address(args.style, args.address, args.action == "add")
    build.apply(quiet=True, no_fetch=True)
    rule = config.address_rule(args.address)
    where = args.address if rule["type"] == "prefix" else f"{rule['value']} (and its subdomains, any port)"
    verb = "now also paints" if args.action == "add" else "no longer paints"
    print(f"omaweb: {args.style} {verb} {where}; reload open pages")
    return 0


def cmd_match(args: argparse.Namespace) -> int:
    index = _index_or_build()
    ids = build.match_url(index, args.url, enabled_only=not args.all)
    if args.json:
        _print_json(ids)
        return 0
    if not ids:
        print("omaweb: no style matches")
        return 0
    for style_id in ids:
        style = next((s for s in index.get("styles") or [] if s["id"] == style_id), None)
        name = (style or {}).get("name") or ""
        suffix = "" if (style or {}).get("enabled") else "  (disabled)"
        print(f"{style_id}  {name}{suffix}")
    return 0


def _darkreader_write(index: dict, cfg: dict, path: str | None,
                      *, asked: bool = False) -> tuple[dict, Path, Path | None]:
    settings = darkreader.build_settings(index, cfg)
    out = darkreader.write_settings(settings)
    if path:
        extra = Path(path).expanduser()
        util.write_json(extra, settings)
    elif asked or _dark_reader_installed():
        # The visible copy (Downloads by default) is only for Dark Reader's
        # file picker: without Dark Reader, nothing goes outside OmaWeb's
        # own folders.
        extra = darkreader.visible_export(cfg)
    else:
        extra = None
    return settings, out, extra


def _darkreader_covered(index: dict, site: str, *, enabled_only: bool = True) -> list[str]:
    """OmaWeb styles that paint ``site`` (enabled ones by default)."""
    urls = [site] if "://" in site else [
        f"https://{site}", f"https://{site.rstrip('/')}/",
    ]
    found: list[str] = []
    for url in urls:
        for style_id in build.match_url(index, url, enabled_only=enabled_only):
            if style_id not in found:
                found.append(style_id)
    return found


def _style_patterns(index: dict, style_id: str) -> list[str]:
    style = next((s for s in index.get("styles") or [] if s.get("id") == style_id), None)
    patterns: list[str] = []
    for block in (style or {}).get("blocks") or []:
        for pattern in darkreader.site_patterns(block.get("matches") or []):
            if pattern not in patterns:
                patterns.append(pattern)
    return patterns


def _tell_reader(out: Path, extra: Path | None) -> None:
    """After a per-site change: OmaWeb's own reader follows by itself; the
    Dark Reader extension needs the file imported again."""
    if reader.engines()["reader"]:
        print("omaweb: OmaWeb's reader follows; open tabs repaint in a second or two")
        return
    print(f"omaweb: Dark Reader settings: {out}")
    if extra and extra != out:
        print(f"omaweb: copy: {extra}")
    print("omaweb: import it in Dark Reader → Settings → Advanced → Import Settings")


def _dark_reader_installed() -> bool:
    return reader.dark_reader_installed()


def _notify(title: str, body: str) -> None:
    if util.which("notify-send"):
        util.run(["notify-send", "-a", "OmaWeb", title, body], timeout=10)


def cmd_sync(args: argparse.Namespace) -> int:
    """What a theme switch runs: rebuild, then refresh the Dark Reader file.

    The extension repaints open tabs by itself once the index is rewritten.
    Dark Reader cannot be configured from outside, so when its colors change
    and Dark Reader is installed, say so once.
    """
    # Lazy: when this bundle has been built once, nothing compiles now; each
    # style compiles the first time a page asks for it (the native host).
    index = build.apply(quiet=True, no_fetch=True, lazy=True)
    # A newer plugin repacks the extension here; the browsers fetch it from
    # their update_url.
    try:
        webext.build()
    except Exception:
        pass
    cfg = config.load()
    before = util.read_json(darkreader.settings_path(), None)
    settings = darkreader.build_settings(index, cfg)
    out = darkreader.write_settings(settings)
    # The visible copy is only for importing, so it is written only when
    # Dark Reader is installed: no stray file in Downloads otherwise.
    if not _dark_reader_installed() or reader.engines(cfg)["reader"]:
        return 0
    copy = darkreader.visible_export(cfg) or out
    if before is not None and before != settings and not args.no_notify:
        where = str(copy).replace(str(util.home()), "~", 1)
        _notify("Dark Reader colors changed",
                f"Import {where} in Dark Reader → Settings → Advanced → "
                "Import Settings to match the new theme.")
    return 0


def _age(stamp: str | None) -> float | None:
    from datetime import datetime, timezone
    if not stamp:
        return None
    try:
        when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    return max(0.0, (datetime.now(timezone.utc) - when).total_seconds() / 86400)


def _refresh_reader(args: argparse.Namespace) -> None:
    """Keep Dark Reader's engine and fixes current, on the same schedule."""
    age = reader.age_days()
    if args.if_older is not None and age is not None and age < args.if_older:
        return
    result = reader.fetch(quiet=args.quiet)
    if result.get("engine"):
        try:
            webext.build()  # a new engine goes out as a new extension build
        except Exception as exc:  # noqa: BLE001
            print(f"omaweb: could not repack the extension: {exc}", file=sys.stderr)


def cmd_refresh(args: argparse.Namespace) -> int:
    """Check upstream for a newer Catppuccin bundle; rebuild when it changed."""
    _refresh_reader(args)
    fix_age = _age(fixes.meta().get("checked_at"))
    if args.if_older is None or fix_age is None or fix_age >= args.if_older:
        fixes.fetch(quiet=args.quiet)
    age = bundle.age_days()
    if args.if_older is not None and age is not None and age < args.if_older:
        if not args.quiet:
            print(f"omaweb: bundle checked {age:.1f} day(s) ago; nothing to do")
        return 0
    result = bundle.fetch(quiet=args.quiet)
    if result.get("error"):
        print(f"omaweb: could not reach upstream ({result['error']})", file=sys.stderr)
        return 1
    if result.get("downloaded"):
        build.apply(quiet=args.quiet, no_fetch=True)
        if not args.quiet:
            print("omaweb: new Catppuccin bundle; styles rebuilt")
    elif not args.quiet:
        print("omaweb: bundle already current")
    return 0


def cmd_darkreader(args: argparse.Namespace) -> int:
    action = args.action
    cfg = config.load()
    index = _index_or_build()

    if action == "copy-to":
        if args.off:
            cfg["darkreader"]["copyTo"] = ""
        elif args.path:
            cfg["darkreader"]["copyTo"] = args.path
        elif args.default:
            cfg["darkreader"]["copyTo"] = config.DEFAULT_COPY_TO
        if args.off or args.path or args.default:
            config.save(cfg)
            darkreader.visible_export(cfg)
        target = darkreader.copy_path(cfg)
        print(f"omaweb: Dark Reader settings: {darkreader.settings_path()}")
        print("omaweb: importable copy: " + (str(target) if target else
              "off (import the file above; in the picker, Ctrl+L and type its path)"))
        return 0

    if action == "list":
        sites = darkreader.user_patterns(cfg)
        if args.json:
            _print_json({"unthemed": sites})
        elif sites:
            print("omaweb: Dark Reader stays off on these sites:")
            for site in sites:
                print(f"  {site}")
        else:
            print("omaweb: no Dark Reader opt-outs; only covered sites are disabled")
        return 0

    if action == "export":
        settings, out, extra = _darkreader_write(index, cfg, args.path, asked=True)
        if args.json:
            _print_json(settings)
            return 0
        covered = len(darkreader.covered_patterns(index))
        unthemed = len(darkreader.user_patterns(cfg))
        print(f"omaweb: Dark Reader settings: {out}")
        if extra and extra != out:
            print(f"omaweb: copy: {extra}")
        print(f"omaweb: {len(settings['disabledFor'])} site pattern(s) disabled in"
              f" Dark Reader ({covered} covered, {unthemed} unthemed)")
        print("omaweb: import it in Dark Reader → Settings → Advanced → Import Settings")
        print("omaweb: run this again after a theme switch; the import applies live")
        return 0

    site = args.site.strip()
    pattern = darkreader.normalize_pattern(site)
    if not pattern:
        print("omaweb: give a site such as example.com or https://example.com/path",
              file=sys.stderr)
        return 2

    if action == "unthemed" and args.remove:
        config.set_unthemed(pattern, False)
        cfg = config.load()
        _, out, extra = _darkreader_write(index, cfg, args.path)
        if args.json:
            _print_json({
                "site": pattern,
                "removed": True,
                "unthemed": darkreader.user_patterns(cfg),
                "settings": str(out),
                "visible": str(extra) if extra else None,
            })
            return 0
        print(f"omaweb: removed {pattern} from the Dark Reader opt-outs")
        _tell_reader(out, extra)
        return 0

    if action == "restore":
        covering = _darkreader_covered(index, site, enabled_only=False)
        restored = [style_id for style_id in covering
                    if not config.is_enabled(cfg, style_id)]
        overrides = cfg.setdefault("overrides", {})
        for style_id in covering:
            overrides[style_id] = True
        config.save(cfg)
        config.set_unthemed(pattern, False)
        if restored:
            build.apply(quiet=True, no_fetch=True)
            index = build.load_index()
        cfg = config.load()
        _, out, extra = _darkreader_write(index, cfg, args.path)
        if args.json:
            _print_json({
                "site": pattern,
                "action": "restore",
                "restoredStyles": restored,
                "coveredStyles": covering,
                "unthemed": darkreader.user_patterns(cfg),
                "settings": str(out),
                "visible": str(extra) if extra else None,
            })
            return 0
        if restored:
            print(f"omaweb: restored {len(restored)} OmaWeb style(s): "
                  f"{', '.join(restored)}")
        elif covering:
            print(f"omaweb: {len(covering)} OmaWeb style(s) already enabled for {pattern}")
        else:
            print(f"omaweb: no OmaWeb style covers {pattern}")
        _tell_reader(out, extra)
        return 0

    covering = _darkreader_covered(index, site)
    broad = [(style_id, len(_style_patterns(index, style_id)))
             for style_id in covering]
    broad = [(style_id, count) for style_id, count in broad if count > 1]
    if covering:
        _set_enabled(covering, False, quiet=True)
        index = build.load_index()

    if action == "take":
        config.set_unthemed(pattern, False)
    else:
        config.set_unthemed(pattern, True)
    cfg = config.load()
    _, out, extra = _darkreader_write(index, cfg, args.path)

    if args.json:
        _print_json({
            "site": pattern,
            "action": action,
            "disabledStyles": covering,
            "unthemed": darkreader.user_patterns(cfg),
            "settings": str(out),
            "visible": str(extra) if extra else None,
        })
        return 0

    if covering:
        print(f"omaweb: disabled {len(covering)} OmaWeb style(s): {', '.join(covering)}")
    else:
        print(f"omaweb: no enabled OmaWeb style covers {pattern}")
    for style_id, count in broad:
        print(f"omaweb: note: {style_id} also covers {count - 1} other site pattern(s)")
    if action == "take":
        print(f"omaweb: Dark Reader now owns {pattern}")
    else:
        print(f"omaweb: {pattern} stays unthemed; Dark Reader is off there")
    _tell_reader(out, extra)
    return 0


ENGINE_NAMES = {"styles": "Catppuccin styles", "reader": "Dark Reader engine", "fixes": "OmaWeb fixes",
                "remap": "variables remap"}


def _engine_report(cfg: dict) -> dict:
    resolved = reader.engines(cfg)
    return {
        "paused": resolved["paused"],
        "styles": resolved["styles"],
        "reader": resolved["reader"],
        "fixes": resolved["fixes"],
        "remap": resolved["remap"],
        "remapSetting": resolved["remapSetting"],
        "modes": resolved["modes"],
        "fixesInstalled": [f["id"] for f in fixes.load()],
        "readerSetting": resolved["readerSetting"],
        "readerVersion": reader.version(),
        "darkReaderExtension": reader.dark_reader_installed(),
        "stylusExtension": reader.stylus_installed(),
    }


def cmd_engine(args: argparse.Namespace) -> int:
    if args.action == "fetch":
        result = reader.fetch(quiet=args.quiet)
        if result.get("engine"):
            webext.build()
        fixes.fetch(quiet=args.quiet)
        return 1 if result.get("error") and not reader.available() else 0

    if args.action == "modes":
        config.set_engine("modes", args.state)
        if not args.quiet:
            print("omaweb: " + ("every site follows the theme" if args.state == "theme" else
                  "a site set to the other mode gets the theme's made-up twin")
                  + "; open tabs follow in a second or two")

    if args.action in ("styles", "reader", "fixes", "remap"):
        value = args.state
        if value == "auto" and args.action not in ("reader", "remap"):
            print(f"omaweb: auto is for the reader; {args.action} take on or off", file=sys.stderr)
            return 2
        config.set_engine(args.action, value if value == "auto" else value == "on")
        if not args.quiet:
            print(f"omaweb: {ENGINE_NAMES[args.action]} {value}; open tabs follow in a second or two")

    report = _engine_report(config.load())
    if args.json:
        _print_json(report)
        return 0
    if args.quiet:
        return 0
    if report["paused"]:
        print("paused:  nothing is painted until: omaweb resume")
    styles = "on" if report["styles"] else "off"
    print(f"styles:  {styles}  (Catppuccin's styles on the sites they cover)")
    setting = report["readerSetting"]
    if not report["readerVersion"]:
        state_text = "not fetched yet — run: omaweb engine fetch"
    elif report["reader"]:
        state_text = "on"
    else:
        state_text = "off"
    if setting == "auto":
        state_text += (" (auto: the Dark Reader extension is installed, so it's left to that)"
                       if report["darkReaderExtension"] else " (auto)")
    version = f", Dark Reader {report['readerVersion']}" if report["readerVersion"] else ""
    remap_text = {True: "on", "sites": "on for the sites fixes pick"}.get(report["remap"], "off")
    if report["remapSetting"] == "auto":
        remap_text += (" (auto: the Dark Reader extension is installed, so it's left to that)"
                       if report["darkReaderExtension"] else " (auto)")
    print(f"remap:   {remap_text}  (color variables pointed at the theme's roles, instead of Dark Reader)")
    print(f"reader:  {state_text}  (every other page{version})")
    print(f"modes:   {report['modes']}  (" + ("every site follows the theme, whatever its own light/dark switch says)"
          if report["modes"] == "theme" else "a site set to the other mode gets the theme's made-up twin)"))
    installed = report["fixesInstalled"]
    print(f"fixes:   {'on' if report['fixes'] else 'off'}  ({len(installed)} from omaweb-fixes"
          + (f": {', '.join(installed)}" if installed else "") + ")")
    if report["stylusExtension"] and report["styles"]:
        print("note:    Stylus is installed too; if it has Catppuccin styles, turn one off:"
              " omaweb engine styles off")
    return 0


def _browsers(args: argparse.Namespace) -> list[str]:
    return getattr(args, "browser", None) or browser.detect()


def cmd_browser(args: argparse.Namespace) -> int:
    if args.action == "detect":
        report = browser.detect_report()
        if args.json:
            _print_json(report)
            return 0
        print("chromium-family: " + (", ".join(report["installed"]) or "none"))
        print("firefox-family:  " + (", ".join(report["firefox"]) or "none")
              + ("  (not supported)" if report["firefox"] else ""))
        print("default:         " + (report["defaultEntry"] or "unknown")
              + (f" ({report['default']})" if report["default"] else ""))
        return 0

    if args.action == "status":
        info = webext.status()
        if args.json:
            _print_json(info)
            return 0
        print(f"extension id: {info['id'] or 'not built — run: omaweb browser install'}")
        for row in info["browsers"]:
            print(f"{row['browser']:<12} policy {row['policy']:<11} "
                  f"host {'yes' if row['host'] else 'no':<4} "
                  f"{'installed' if row['installed'] else 'not installed yet (restart the browser)'}"
                  )
        return 0

    if args.action == "install":
        browsers = _browsers(args)
        built = webext.build()
        hosts = webext.install_hosts(browsers)
        policy = [] if args.no_policy else webext.install_policy(
            browsers, interactive=sys.stdin.isatty())
        legacy = browser.unwire(LEGACY_ASSET_DIR, list(browser.FLAG_FILES))
        if args.json:
            _print_json({"build": built, "hosts": hosts, "policy": policy, "legacy": legacy})
            return 0
        if not args.quiet:
            print(f"omaweb: extension {built['id']} {built['version']}"
                  + (" (repacked)" if built["rebuilt"] else ""))
            for row in policy:
                print(f"omaweb: policy {row['state']:<9} {row['dir']}")
            if any(row["changed"] for row in legacy):
                print("omaweb: removed the old --load-extension flag from browser flag files")
        return 1 if any("needs sudo" in row["state"] for row in policy) else 0

    # remove
    hosts = webext.remove_hosts()
    policy = webext.remove_policy(interactive=sys.stdin.isatty())
    browser.unwire(LEGACY_ASSET_DIR, list(browser.FLAG_FILES))
    if not args.keep_files:
        webext.remove_files()
    if args.json:
        _print_json({"hosts": hosts, "policy": policy})
    elif not args.quiet:
        for row in policy:
            print(f"omaweb: policy {row['state']:<9} {row['dir']}")
        print("omaweb: extension removed; the browser drops it on its next start")
    return 1 if any("needs sudo" in row["state"] for row in policy) else 0


def cmd_theme(args: argparse.Namespace) -> int:
    cfg = config.load(create=True)

    if args.action == "list":
        names = palette.available_themes()
        pinned = str(cfg.get("theme") or palette.AUTO)
        desktop = util.theme_name()
        if args.json:
            _print_json({
                "pinned": pinned,
                "desktop": desktop,
                "themes": names,
            })
            return 0
        if not names:
            print("omaweb: no Omarchy themes found under "
                  + ", ".join(str(p) for p in palette.theme_roots()))
            return 0
        for name in names:
            marks = []
            if name == pinned:
                marks.append("pinned")
            if name == desktop:
                marks.append("desktop")
            suffix = f"  ({', '.join(marks)})" if marks else ""
            print(f"{name}{suffix}")
        if pinned == palette.AUTO:
            print(f"\nauto → {desktop} (follows the desktop)")
        return 0

    if args.action == "show":
        resolved = palette.resolve_theme()
        if args.json:
            _print_json(resolved)
            return 0
        origin = "auto" if resolved["auto"] else f"pinned, desktop {resolved['desktop']}"
        print(f"omaweb theme: {resolved['name']} ({resolved['mode']})  [{origin}]")
        if resolved["missing"]:
            print(f"omaweb: pinned theme {resolved['requested']!r} is not installed;"
                  f" falling back to {resolved['name']}")
        print(f"colors:       {resolved['path']}")
        print(f"background:   {resolved['roles']['base']}")
        print(f"text:         {resolved['roles']['text']}")
        print(f"accent:       {resolved['roles']['mauve']}")
        return 0

    if args.action == "auto":
        cfg["theme"] = palette.AUTO
    else:
        name = args.name.strip()
        # Picking the desktop's own theme unpins, like the picker plugins:
        # OmaWeb then follows the next theme switch instead of staying behind.
        if name == util.theme_name():
            cfg["theme"] = palette.AUTO
        elif not palette.find_theme(name):
            print(f"omaweb: no installed theme named {name!r}", file=sys.stderr)
            available = palette.available_themes()
            if available:
                print("omaweb: available: " + ", ".join(available), file=sys.stderr)
            return 2
        else:
            cfg["theme"] = name

    config.save(cfg)
    if not args.no_apply:
        build.apply(quiet=args.quiet, no_fetch=True)
    if not args.quiet:
        resolved = palette.resolve_theme()
        origin = "auto" if resolved["auto"] else "pinned"
        print(f"omaweb: theme {resolved['name']} ({resolved['mode']}, {origin})"
              + ("" if args.no_apply else " — applied"))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    index = util.read_json(util.index_path())
    cfg = config.load()
    theme = (index or {}).get("theme") or {}
    counts = (index or {}).get("counts") or {}
    if not theme:
        # No build yet: still report the live Omarchy theme instead of "unknown".
        colors, _text = palette.read_colors()
        theme = {"name": util.theme_name() or "unknown",
                 "mode": palette.theme_mode(colors, "dark") if colors else None}
    dr_path = darkreader.settings_path()
    dr_unthemed = darkreader.user_patterns(cfg)
    ext = webext.status()
    if args.json:
        _print_json({
            "version": util.VERSION,
            "theme": theme,
            "counts": counts,
            "darkreader": {"path": str(dr_path), "exists": dr_path.exists(),
                           "unthemed": dr_unthemed},
            "engines": _engine_report(cfg),
            "extension": ext,
            "bundle": bundle.age_days(),
            "config": cfg,
            "index": str(util.index_path()),
            "build": (index or {}).get("build"),
        })
        return 0
    pinned = str(cfg.get("theme") or palette.AUTO)
    theme_note = "" if pinned == palette.AUTO else f" — pinned; desktop {util.theme_name()}"
    print(f"OmaWeb {util.VERSION}")
    print(f"theme:   {theme.get('name') or 'unknown'} ({theme.get('mode') or '?'}){theme_note}")
    print(f"styles:  {counts.get('enabled', 0)}/{counts.get('total', 0)} enabled, "
          f"{counts.get('errors', 0)} compile error(s), "
          f"{counts.get('skipped', 0)} skipped")
    age = bundle.age_days()
    print(f"bundle:  {'not fetched' if age is None else f'{age:.0f} day(s) old'} "
          "(refreshed after omarchy update when older than a week; now: omaweb fetch)")
    print(f"extension: {ext['id'] or 'not installed — run: omaweb browser install'}")
    for row in ext["browsers"]:
        print(f"  {row['browser']:<12} policy {row['policy']}, "
              f"{'installed' if row['installed'] else 'not installed yet (restart the browser)'}")
    engines = _engine_report(cfg)
    print(f"engines: styles {'on' if engines['styles'] else 'off'}, reader "
          f"{'on' if engines['reader'] else 'off'}"
          + (f" (Dark Reader {engines['readerVersion']})" if engines["readerVersion"] else "")
          + " — omaweb engine")
    print(f"darkreader: {dr_path} "
          f"({'present' if dr_path.exists() else 'missing — run: omaweb darkreader export'})")
    if dr_unthemed:
        print(f"unthemed: {', '.join(dr_unthemed)} (Dark Reader off)")
    print(f"config:  {util.config_path()}")
    return 0


def _check(rows: list[tuple[str, str, str]], status: str, name: str, detail: str) -> None:
    rows.append((status, name, detail))


def cmd_doctor(args: argparse.Namespace) -> int:
    rows: list[tuple[str, str, str]] = []

    if sys.version_info >= (3, 9):
        _check(rows, "PASS", "python", sys.version.split()[0])
    else:
        _check(rows, "FAIL", "python", f"{sys.version.split()[0]} (need >= 3.9)")

    lessc = util.lessc_path()
    if lessc:
        try:
            version = util.run([lessc, "--version"], timeout=15).stdout.strip()
        except Exception:  # noqa: BLE001
            version = "unknown"
        _check(rows, "PASS", "lessc", f"{lessc} ({version})")
    else:
        _check(rows, "FAIL", "lessc", "missing — npm install --prefix "
               f"{util.share_dir()}/less less@4")

    lib = util.plugin_dir() / "lib" / "vendor" / "less" / "lib" / "std" / "v1.less"
    _check(rows, "PASS" if lib.exists() else "FAIL", "less library", str(lib))

    resolved = palette.resolve_theme()
    colors = Path(resolved["path"])
    if resolved["missing"]:
        _check(rows, "WARN", "theme",
               f"{resolved['requested']!r} not installed; using {resolved['name']} ({colors})")
    elif colors.exists():
        note = "" if resolved["auto"] else f"; desktop {resolved['desktop']}"
        _check(rows, "PASS", "theme",
               f"{resolved['name']} ({colors}){note}")
    else:
        _check(rows, "WARN", "theme", f"no colors.toml at {colors}")

    bundle_path = util.bundle_cache()
    if bundle_path.exists():
        _check(rows, "PASS", "bundle", f"{bundle_path} ({bundle_path.stat().st_size} bytes)")
    else:
        _check(rows, "WARN", "bundle", "not cached — run: omaweb fetch")

    index = util.read_json(util.index_path())
    if isinstance(index, dict) and index.get("styles"):
        counts = index.get("counts") or {}
        _check(rows, "PASS", "build", f"{(index.get('build') or '?')} "
               f"({counts.get('enabled', 0)}/{counts.get('total', 0)} enabled)")
    else:
        _check(rows, "WARN", "build", "not generated — run: omaweb apply")

    ext = webext.status()
    _check(rows, "PASS" if ext["crx"] else "WARN", "extension",
           f"{ext['id']} ({ext['crx']})" if ext["crx"] else "not built — run: omaweb browser install")
    report = browser.detect_report()
    _check(rows, "PASS" if report["installed"] else "WARN", "browsers",
           ", ".join(report["installed"]) or "none detected — install a Chromium-family browser")
    for row in ext["browsers"]:
        if row["policy"] == "unsupported":
            _check(rows, "WARN", row["browser"], "no policy directory known; load "
                   f"{webext.unpacked_dir()} by hand in its extensions page")
            continue
        detail = f"policy {row['policy']}, host {'registered' if row['host'] else 'missing'}, " + (
            "installed" if row["installed"] else "not installed yet (restart the browser)")
        good = row["policy"] == "current" and row["host"]
        _check(rows, "PASS" if good else "WARN", row["browser"],
               detail if good else detail + " — run: omaweb browser install")
    if report["firefox"]:
        _check(rows, "WARN", "firefox",
               ", ".join(report["firefox"]) + " — not supported (unsigned extensions)")
    age = bundle.age_days()
    if age is not None and age > 30:
        _check(rows, "WARN", "bundle age", f"{age:.0f} days — run: omaweb fetch && omaweb apply")

    if reader.available():
        resolved = reader.engines()
        detail = f"Dark Reader {reader.version() or '?'}, " + ("on" if resolved["reader"] else "off")
        if not reader.packed_script()[1]:
            detail += "; accent patch not applied (Dark Reader changed; links keep site colors)"
        if resolved["readerSetting"] == "auto" and not resolved["reader"]:
            detail += " (the Dark Reader extension is installed)"
        _check(rows, "PASS", "reader", detail)
    else:
        _check(rows, "WARN", "reader", "Dark Reader's engine not fetched — run: omaweb engine fetch")
    fix_info = fixes.meta()
    installed = [f["id"] for f in fixes.load()]
    refused = fix_info.get("refused") or {}
    _check(rows, "WARN" if refused else "PASS", "fixes",
           f"{len(installed)} installed" + (f" ({', '.join(installed)})" if installed else "")
           + (f"; refused: {', '.join(refused)}" if refused else "")
           + ("" if fix_info.get("checked_at") else " — run: omaweb engine fetch"))
    if reader.stylus_installed() and reader.engines()["styles"]:
        _check(rows, "WARN", "stylus", "Stylus is installed too; if it has Catppuccin styles, "
               "turn one off: omaweb engine styles off")

    try:
        config.load()
        _check(rows, "PASS", "config", str(util.config_path()))
    except Exception as exc:  # noqa: BLE001
        _check(rows, "FAIL", "config", str(exc))

    if args.json:
        _print_json([{"status": s, "check": n, "detail": d} for s, n, d in rows])
    else:
        for status, name, detail in rows:
            print(f"{status:<4} {name:<14} {detail}")
    return 1 if any(s == "FAIL" for s, _, _ in rows) else 0


def cmd_version(_args: argparse.Namespace) -> int:
    print(f"omaweb {util.VERSION}")
    return 0


# --------------------------------------------------------------------------- parser

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="omaweb",
        description="Websites in the active Omarchy theme: Catppuccin styles, a site's own color variables remapped, or Dark Reader's engine in its colors.",
    )
    parser.add_argument("--version", action="version", version=f"omaweb {util.VERSION}")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("apply", help="compile the bundle and publish it")
    p.add_argument("--force", action="store_true", help="recompile from scratch")
    p.add_argument("--no-fetch", action="store_true", help="use the cached bundle")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--jobs", type=int, default=None)
    p.add_argument("--timeout", type=int, default=90)
    p.set_defaults(func=cmd_apply)

    p = sub.add_parser("sync", help="theme-switch step: rebuild and refresh Dark Reader's file")
    p.add_argument("--no-notify", action="store_true")
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("refresh", help="fetch a newer Catppuccin bundle and rebuild if it changed")
    p.add_argument("--if-older", type=float, metavar="DAYS",
                   help="skip when the bundle was checked less than DAYS ago")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_refresh)

    p = sub.add_parser("fetch", help="download the Catppuccin bundle")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("scan", help="compare the cached bundle with upstream")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("state", help="export/import the portable config")
    st = p.add_subparsers(dest="action", required=True)
    e = st.add_parser("export", help="write a portable state bundle")
    e.add_argument("file", nargs="?", default=None,
                   help="destination (default ~/omaweb-state.json; - for stdout)")
    e.set_defaults(func=cmd_state)
    i = st.add_parser("import", help="merge a portable state bundle into this box")
    i.add_argument("file")
    i.add_argument("--replace", action="store_true",
                   help="replace config instead of merging")
    i.add_argument("--json", action="store_true")
    i.set_defaults(func=cmd_state)

    p = sub.add_parser("list", help="list styles in the current build")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--enabled", action="store_true")
    group.add_argument("--disabled", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("enable", help="enable styles (live, no re-import)")
    p.add_argument("ids", nargs="*")
    p.add_argument("--all", action="store_true",
                   help="every style in the current build")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_enable)

    p = sub.add_parser("disable", help="disable styles (live, no re-import)")
    p.add_argument("ids", nargs="*")
    p.add_argument("--all", action="store_true", help="every style in the current build")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_disable)

    for name, text in (("pause", "stop painting every page until resume"),
                       ("resume", "paint again, every switch as it was")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--quiet", action="store_true")
        p.set_defaults(func=cmd_pause, cmd=name)

    p = sub.add_parser("reset",
                       help="clear per-style overrides and Dark Reader opt-outs")
    p.add_argument("--dry-run", action="store_true",
                   help="show what would be cleared")
    p.add_argument("--yes", action="store_true", help="do not ask")
    p.add_argument("--json", action="store_true")
    p.add_argument("--path", default=None,
                   help="also write to FILE (default ~/Downloads/omaweb-darkreader.json)")
    p.set_defaults(func=cmd_reset)

    p = sub.add_parser("address", help="point a style at your own address too (a NAS, a local app)")
    p.add_argument("action", choices=["add", "remove", "list"])
    p.add_argument("style", nargs="?")
    p.add_argument("address", nargs="?",
                   help="a host (nas.lan, 192.168.1.5: any port) or an http(s):// address")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_address)

    p = sub.add_parser("match", help="which styles match a URL")
    p.add_argument("url")
    p.add_argument("--all", action="store_true",
                   help="include disabled styles")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_match)

    p = sub.add_parser("darkreader", help="generate and manage Dark Reader settings")
    dr = p.add_subparsers(dest="action", required=True)

    d = dr.add_parser("export", help="write settings JSON for the current theme")
    d.add_argument("--json", action="store_true")
    d.add_argument("--path", default=None,
                   help="also write to FILE (default ~/Downloads/omaweb-darkreader.json)")

    t = dr.add_parser("take", help="let Dark Reader theme a site OmaWeb covers")
    t.add_argument("site", help="host, host/path or URL")
    t.add_argument("--json", action="store_true")
    t.add_argument("--path", default=None,
                   help="also write to FILE (default ~/Downloads/omaweb-darkreader.json)")

    u = dr.add_parser("unthemed",
                      help="leave a site unthemed: no Catppuccin, no Dark Reader")
    u.add_argument("site", help="host, host/path or URL")
    u.add_argument("--remove", action="store_true",
                   help="let Dark Reader theme the site again")
    u.add_argument("--json", action="store_true")
    u.add_argument("--path", default=None,
                   help="also write to FILE (default ~/Downloads/omaweb-darkreader.json)")

    r = dr.add_parser("restore",
                      help="bring Catppuccin back on a site and re-export Dark Reader")
    r.add_argument("site", help="host, host/path or URL")
    r.add_argument("--json", action="store_true")
    r.add_argument("--path", default=None,
                   help="also write to FILE (default ~/Downloads/omaweb-darkreader.json)")

    c = dr.add_parser("copy-to", help="where the importable copy goes (default ~/Downloads)")
    c.add_argument("path", nargs="?", help="new location for the copy")
    c.add_argument("--off", action="store_true", help="no copy; import the file in ~/.local/share")
    c.add_argument("--default", action="store_true", help="back to ~/Downloads")

    lst = dr.add_parser("list", help="list sites kept unthemed")
    lst.add_argument("--json", action="store_true")

    p.set_defaults(func=cmd_darkreader)

    p = sub.add_parser("engine", help="switch the engines: Catppuccin styles, the remap, Dark Reader's, fixes")
    en = p.add_subparsers(dest="action")
    p.set_defaults(func=cmd_engine, action="show", json=False, quiet=False)
    e = en.add_parser("show", help="which engines paint")
    e.add_argument("--json", action="store_true")
    e = en.add_parser("styles", help="Catppuccin's styles on or off")
    e.add_argument("state", choices=["on", "off"])
    e.add_argument("--quiet", action="store_true")
    e = en.add_parser("reader", help="Dark Reader's engine on, off or auto")
    e.add_argument("state", choices=["on", "off", "auto"])
    e.add_argument("--quiet", action="store_true")
    e = en.add_parser("remap", help="the variables remap on, off or auto")
    e.add_argument("state", choices=["on", "off", "auto"])
    e.add_argument("--quiet", action="store_true")
    e = en.add_parser("fixes", help="OmaWeb's per-site fixes on or off")
    e.add_argument("state", choices=["on", "off"])
    e.add_argument("--quiet", action="store_true")
    e = en.add_parser("modes", help="theme: sites follow the theme; site: a site's own light/dark switch picks the theme or its made-up twin")
    e.add_argument("state", choices=["theme", "site"])
    e.add_argument("--quiet", action="store_true")
    e = en.add_parser("fetch", help="download or update Dark Reader's engine and fixes, and OmaWeb's fixes")
    e.add_argument("--quiet", action="store_true")

    p = sub.add_parser("browser", help="install the OmaWeb extension into Chromium-family browsers")
    br = p.add_subparsers(dest="action", required=True)
    b = br.add_parser("detect", help="what is installed, and what is the default")
    b.add_argument("--json", action="store_true")
    b = br.add_parser("status", help="per-browser policy, host and install state")
    b.add_argument("--json", action="store_true")
    b = br.add_parser("install", help="pack the extension, register the host, write the policy (sudo)")
    b.add_argument("browser", nargs="*")
    b.add_argument("--no-policy", action="store_true", help="skip the root policy write")
    b.add_argument("--quiet", action="store_true")
    b.add_argument("--json", action="store_true")
    b = br.add_parser("remove", help="remove the policy (sudo), host registrations and packed files")
    b.add_argument("--keep-files", action="store_true")
    b.add_argument("--quiet", action="store_true")
    b.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_browser)

    p = sub.add_parser("theme", help="choose which Omarchy theme OmaWeb renders in")
    th = p.add_subparsers(dest="action", required=True)
    t = th.add_parser("show", help="show the resolved OmaWeb theme")
    t.add_argument("--json", action="store_true")
    t = th.add_parser("list", help="list installed Omarchy themes")
    t.add_argument("--json", action="store_true")
    t = th.add_parser("use", help="pin OmaWeb to an installed theme")
    t.add_argument("name")
    t.add_argument("--no-apply", action="store_true")
    t.add_argument("--quiet", action="store_true")
    t = th.add_parser("auto", help="follow the desktop theme again")
    t.add_argument("--no-apply", action="store_true")
    t.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_theme)

    p = sub.add_parser("status", help="summarise the current state")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("doctor", help="check the installation")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("version")
    p.set_defaults(func=cmd_version)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        return cmd_status(argparse.Namespace(json=False))
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001
        print(f"omaweb: {type(exc).__name__}: {exc}", file=sys.stderr)
        if os.environ.get("OMAWEB_DEBUG"):
            raise
        return 1
