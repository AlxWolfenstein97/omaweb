#!/usr/bin/env python3
"""Does every OmaWeb patch still fit the newest Dark Reader?

OmaWeb downloads whatever Dark Reader npm calls latest and patches it in
place. When Dark Reader rewrites a spot a patch hooks into, that patch is
skipped, or the whole accent patch is (patch_script leaves a changed engine
alone), and pages quietly lose a fix. This downloads the newest engine the
same way OmaWeb does and says, patch by patch, whether its anchor is still
there exactly once. Any missing one fails the run, before an update reaches
anybody's browser.

    python3 tests/darkreader_newest.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from omaweb import reader  # noqa: E402


def once(text: str, needle: str) -> bool:
    return text.count(needle) == 1


def main() -> int:
    latest = json.loads(reader._get(reader.LATEST_URL).decode("utf-8"))
    tarball = reader._get(str(latest["dist"]["tarball"]), timeout=120)
    reader._check_integrity(tarball, str(latest["dist"].get("integrity") or ""))
    # Read the way OmaWeb reads its copy (read_text): Dark Reader ships CRLF.
    raw = reader._unpack(tarball)[reader.SCRIPT_NAME].decode("utf-8")
    text = raw.replace("\r\n", "\n").replace("\r", "\n")

    checks = {f"accent patch: {kind}": once(text, anchor)
              for kind, anchor in reader.PATCH_TARGETS.items()}
    checks |= {
        "light-dark()": once(text, reader.LIGHT_DARK[0]),
        "light half of light-dark()": len(reader.LIGHT_HALF.findall(text)) == 1,
        "constructed colors": once(text, reader.CONSTRUCTED[0]),
        "body underlay": once(text, reader.BODY_UNDER[0]),
        "url() variables": once(text, reader.URL_VAR_ANCHOR),
        "SVG pictures": once(text, reader.SVG_ANCHOR),
        "gradient ink": once(text, reader.INK_GUARD) and once(text, reader.INK_ANCHOR),
        "literal fallbacks": once(text, reader.LITERAL_ANCHOR),
        "literal fallbacks, first match": once(text, reader.LITERAL_FIRST[0]),
        "hsl parts": once(text, reader.HSL_PARTS[0]),
    }
    patched, ok = reader.patch_script(text)
    # Some fill hooks anchor on what an earlier patch wrote, so look for each
    # hook's result in the patched engine rather than its anchor in the raw one.
    checks |= {f"fill: {name}": hook[1] in patched for name, hook in reader.FILL_HOOKS.items()}
    checks["whole patch applies"] = ok and "__omawebSnap(" in patched

    lines = [f"## Dark Reader {latest['version']} (npm latest)", ""]
    lines += [f"- {'ok' if good else '**MISSING**'}: {name}" for name, good in checks.items()]
    report = "\n".join(lines) + "\n"
    print(report)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a") as out:
            out.write(report)
    if not all(checks.values()):
        return 1
    if latest["version"] != reader.PINNED_VERSION:
        note = (f"Dark Reader {latest['version']} fits OmaWeb's patches; the pin is "
                f"{reader.PINNED_VERSION}. Move PINNED_VERSION and PINNED_INTEGRITY "
                f"({latest['dist'].get('integrity')}) in lib/omaweb/reader.py.")
        print(f"::notice::{note}")
        if path:
            with open(path, "a") as out:
                out.write(f"\n**Pin can move:** {note}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
