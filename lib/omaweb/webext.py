"""Install the OmaWeb extension into Chromium-family browsers.

This follows how Omarchy ships its own browser extensions:

  - The extension is packed into a .crx with a key made once on this machine,
    and force-installed through each browser's enterprise policy directory
    (ExtensionInstallForcelist pointing at a local updates.xml). Branded
    Chrome ignores --load-extension since Chrome 137, and policy works the
    same in Chrome, Chromium, Brave and Edge. Writing the policy needs root
    once; everything else lives in the user's home.
  - A native messaging host manifest per browser lets the extension talk to
    bin/omaweb-host, which serves the compiled CSS.

The unpacked copy carries the same public key, so the id is identical for
anyone who prefers loading it by hand from chrome://extensions.
"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from . import browser, util

HOST_NAME = "io.github.alxwolfenstein97.omaweb"
POLICY_FILE = "omaweb.json"

# Policy directories, as Omarchy's own browser-policy helper uses them.
POLICY_DIRS = {
    "chrome": Path("/etc/opt/chrome/policies/managed"),
    "chromium": Path("/etc/chromium/policies/managed"),
    "brave": Path("/etc/brave/policies/managed"),
    "brave-origin": Path("/etc/brave/policies/managed"),
    "edge": Path("/etc/opt/edge/policies/managed"),
}

# Per-browser config roots that hold NativeMessagingHosts/.
CONFIG_ROOTS = {
    "chrome": "google-chrome",
    "chromium": "chromium",
    "brave": "BraveSoftware/Brave-Browser",
    "brave-origin": "BraveSoftware/Brave-Origin",
    "edge": "microsoft-edge",
    "vivaldi": "vivaldi",
}


def source_dir() -> Path:
    return util.plugin_dir() / "extension"


def root() -> Path:
    return util.share_dir() / "webext"


def key_path() -> Path:
    return root() / "key.pem"


def unpacked_dir() -> Path:
    return root() / "OmaWeb"


def crx_path() -> Path:
    return root() / "OmaWeb.crx"


def updates_path() -> Path:
    return root() / "updates.xml"


def ensure_key() -> Path:
    key = key_path()
    if not key.exists():
        key.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["openssl", "genrsa", "-out", str(key), "2048"],
            check=True, capture_output=True, timeout=60,
        )
        key.chmod(0o600)
    return key


def public_der() -> bytes:
    out = subprocess.run(
        ["openssl", "rsa", "-in", str(ensure_key()), "-pubout", "-outform", "DER"],
        check=True, capture_output=True, timeout=30,
    )
    return out.stdout


def extension_id() -> str | None:
    if not key_path().exists():
        return None
    digest = hashlib.sha256(public_der()).hexdigest()[:32]
    return digest.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))


def _manifest(version: str) -> dict[str, Any]:
    manifest = json.loads((source_dir() / "manifest.json").read_text(encoding="utf-8"))
    manifest["version"] = version
    manifest["key"] = base64.b64encode(public_der()).decode("ascii")
    # Without it, Chrome checks the Web Store for updates of a policy-installed
    # extension, finds nothing, and keeps the first version it installed.
    manifest["update_url"] = f"file://{updates_path()}"
    return manifest


def _packer() -> str | None:
    """Any Chromium-family browser can pack a .crx with --pack-extension."""
    for names in browser.BINARIES.values():
        found = util.which(*names)
        if found:
            return found
    return None


def build() -> dict[str, Any]:
    """Refresh the unpacked copy, and repack the .crx when it changed."""
    from . import reader

    ensure_key()
    out = unpacked_dir()
    files = {p.name: p.read_bytes() for p in source_dir().iterdir()
             if p.is_file() and p.name != "manifest.json"}
    # Dark Reader's engine, with its license, when OmaWeb has fetched it.
    if reader.available():
        files["darkreader.js"] = reader.script_path().read_bytes()
        license_file = reader.root() / "LICENSE"
        if license_file.exists():
            files["darkreader.LICENSE"] = license_file.read_bytes()
    fingerprint = hashlib.sha256(
        util.VERSION.encode() + (source_dir() / "manifest.json").read_bytes()
        + b"".join(k.encode() + v for k, v in sorted(files.items()))).hexdigest()
    stamp = root() / "build.sha256"
    fresh = (stamp.exists() and stamp.read_text().strip() == fingerprint
             and crx_path().exists() and updates_path().exists())
    # The browser only takes a build with a higher version, and the engine
    # updates between plugin releases, so every new build adds one to a
    # fourth number: 1.1.6.1, 1.1.6.2, ... A plugin release starts a higher
    # base, which still sorts above.
    serial_path = root() / "build.serial"
    try:
        serial = int(serial_path.read_text().strip())
    except (OSError, ValueError):
        serial = 0
    if not fresh:
        serial += 1
    manifest = _manifest(f"{util.VERSION}.{serial}" if serial else util.VERSION)
    files["manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    if not fresh:
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        for name, data in files.items():
            (out / name).write_bytes(data)
        packer = _packer()
        if not packer:
            raise RuntimeError("no Chromium-family browser found to pack the extension")
        with tempfile.TemporaryDirectory() as profile:
            subprocess.run(
                [packer, "--headless=new", f"--user-data-dir={profile}",
                 f"--pack-extension={out}", f"--pack-extension-key={key_path()}"],
                capture_output=True, timeout=120,
            )
        packed = out.with_suffix(".crx")
        if not packed.exists():
            raise RuntimeError(f"{Path(packer).name} did not pack the extension")
        packed.replace(crx_path())
        crx_path().chmod(0o644)
        util.atomic_write(updates_path(), (
            "<?xml version='1.0' encoding='UTF-8'?>\n"
            "<gupdate xmlns='http://www.google.com/update2/response' protocol='2.0'>\n"
            f"  <app appid='{extension_id()}'>\n"
            f"    <updatecheck codebase='file://{crx_path()}' version='{manifest['version']}' />\n"
            "  </app>\n"
            "</gupdate>\n"
        ))
        stamp.write_text(fingerprint + "\n")
        serial_path.write_text(f"{serial}\n")
    # The browser reads these files as the user, but keep them readable.
    for path in (root(), unpacked_dir()):
        path.chmod(0o755)
    return {"id": extension_id(), "crx": str(crx_path()), "rebuilt": not fresh,
            "version": manifest["version"]}


def policy_json() -> str:
    entry = f"{extension_id()};file://{updates_path()}"
    return json.dumps({"ExtensionInstallForcelist": [entry]}, indent=2) + "\n"


def policy_targets(browsers: list[str]) -> list[Path]:
    seen: list[Path] = []
    for name in browsers:
        directory = POLICY_DIRS.get(name)
        if directory and directory not in seen:
            seen.append(directory)
    return seen


def policy_state(directory: Path) -> str:
    path = directory / POLICY_FILE
    if not path.exists():
        return "missing"
    try:
        return "current" if path.read_text(encoding="utf-8") == policy_json() else "stale"
    except OSError:
        return "unreadable"


def _sudo(args: list[str], *, interactive: bool) -> bool:
    cmd = ["sudo"] + ([] if interactive else ["-n"]) + args
    return subprocess.run(cmd, capture_output=not interactive).returncode == 0


def install_policy(browsers: list[str], *, interactive: bool) -> list[dict[str, Any]]:
    """Write the force-install policy where it is missing or stale (root)."""
    rows = []
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
        tmp.write(policy_json())
        staged = tmp.name
    try:
        for directory in policy_targets(browsers):
            state = policy_state(directory)
            if state == "current":
                rows.append({"dir": str(directory), "state": "current"})
                continue
            ok = _sudo(["install", "-D", "-m", "0644", "-o", "root", "-g", "root",
                        staged, str(directory / POLICY_FILE)], interactive=interactive)
            rows.append({"dir": str(directory), "state": "written" if ok else f"{state} (needs sudo)"})
    finally:
        Path(staged).unlink(missing_ok=True)
    return rows


def remove_policy(*, interactive: bool) -> list[dict[str, Any]]:
    rows = []
    for directory in dict.fromkeys(POLICY_DIRS.values()):
        path = directory / POLICY_FILE
        if not path.exists():
            continue
        ok = _sudo(["rm", "-f", str(path)], interactive=interactive)
        rows.append({"dir": str(directory), "state": "removed" if ok else "left (needs sudo)"})
    return rows


def host_manifest_paths(browsers: list[str]) -> list[Path]:
    base = browser.flags_dir()
    return [base / CONFIG_ROOTS[b] / "NativeMessagingHosts" / f"{HOST_NAME}.json"
            for b in browsers if b in CONFIG_ROOTS]


def install_hosts(browsers: list[str]) -> list[str]:
    ext = extension_id()
    body = json.dumps({
        "name": HOST_NAME,
        "description": "OmaWeb: serves compiled userstyles to the OmaWeb extension",
        "path": str(util.plugin_dir() / "bin" / "omaweb-host"),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{ext}/"],
    }, indent=2) + "\n"
    written = []
    for path in host_manifest_paths(browsers):
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_text(encoding="utf-8") != body:
            util.atomic_write(path, body)
            written.append(str(path))
    return written


def remove_hosts() -> list[str]:
    removed = []
    for path in host_manifest_paths(list(CONFIG_ROOTS)):
        if path.exists():
            path.unlink()
            removed.append(str(path))
    return removed


def _profile_dirs(name: str) -> list[Path]:
    """Every user profile folder of a browser: Default, Profile 1, Profile 2, ...

    The force-install policy reaches every profile, so checks must too. Guest
    and System profiles are left out: they never keep extensions."""
    if name not in CONFIG_ROOTS:
        return []
    root_dir = browser.flags_dir() / CONFIG_ROOTS[name]
    found = [root_dir / "Default"] if (root_dir / "Default").is_dir() else []
    found += sorted(p for p in root_dir.glob("Profile *") if (p / "Preferences").is_file())
    return found


def _extension_dirs(name: str) -> list[Path]:
    ext = extension_id()
    if not ext:
        return []
    return [d / "Extensions" / ext for d in _profile_dirs(name) if (d / "Extensions" / ext).is_dir()]


def installed_in_profile(name: str) -> bool:
    """Has the browser installed the extension in at least one profile?"""
    return bool(_extension_dirs(name))


def _installed_manifests(name: str) -> list[dict[str, Any]]:
    """The manifest of the newest copy in each profile that has one."""
    found = []
    for base in _extension_dirs(name):
        copies = sorted(base.glob("*/manifest.json"))
        manifest = util.read_json(copies[-1], None) if copies else None
        if manifest:
            found.append(manifest)
    return found


def stranded(name: str) -> bool:
    """Any profile holds a copy from before 1.1.5, without update_url: the browser never updates it."""
    return any(
        "update_url" not in found and found.get("version") != util.VERSION
        for found in _installed_manifests(name)
    )


# Where each browser's main executable lives, to tell whether it is running.
RUNNING_EXE = {
    "chrome": ("/opt/google/chrome/chrome",),
    "chromium": ("/usr/lib/chromium/chromium", "/usr/lib/chromium-browser/chromium-browser"),
    "brave": ("/opt/brave-bin/brave", "/opt/brave.com/brave/brave", "/opt/brave/brave"),
    "brave-origin": ("/opt/brave.com/brave-origin/brave",),
    "edge": ("/opt/microsoft/msedge/msedge",),
}


def _running(name: str) -> bool:
    wanted = set(RUNNING_EXE.get(name, ()))
    for proc in Path("/proc").glob("[0-9]*/exe"):
        try:
            if str(proc.resolve()) in wanted:
                return True
        except OSError:
            continue
    return False


def unstrand(browsers: list[str], *, interactive: bool, wait: float = 20.0) -> list[str]:
    """One-time reinstall of a copy stranded without update_url.

    The browser watches its policy folder: dropping the force-install entry
    uninstalls the extension within seconds, and restoring it installs the
    current build, which carries update_url. Only while the browser runs, so
    it sees both steps. Returns the browsers that were reinstalled.
    """
    done = []
    for name in browsers:
        directory = POLICY_DIRS.get(name)
        if not directory or not stranded(name) or not _running(name):
            continue
        if policy_state(directory) != "current":
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
            tmp.write(json.dumps({"ExtensionInstallForcelist": []}, indent=2) + "\n")
            empty = tmp.name
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
            tmp.write(policy_json())
            full = tmp.name
        target = str(directory / POLICY_FILE)
        try:
            if not _sudo(["install", "-m", "0644", "-o", "root", "-g", "root", empty, target],
                         interactive=interactive):
                continue
            # Only open profiles react, so wait for the first one to drop it.
            before = len(_extension_dirs(name))
            deadline = time.monotonic() + wait
            while len(_extension_dirs(name)) >= before > 0 and time.monotonic() < deadline:
                time.sleep(0.5)
            _sudo(["install", "-m", "0644", "-o", "root", "-g", "root", full, target],
                  interactive=interactive)
            done.append(name)
        finally:
            Path(empty).unlink(missing_ok=True)
            Path(full).unlink(missing_ok=True)
    return done


def status() -> dict[str, Any]:
    browsers = browser.detect()
    return {
        "id": extension_id(),
        "crx": str(crx_path()) if crx_path().exists() else None,
        "browsers": [
            {
                "browser": name,
                "policy": policy_state(POLICY_DIRS[name]) if name in POLICY_DIRS else "unsupported",
                "host": any(p.exists() for p in host_manifest_paths([name])),
                "installed": installed_in_profile(name),
                "stranded": stranded(name),
            }
            for name in browsers
        ],
    }


def remove_files() -> None:
    if root().exists():
        shutil.rmtree(root())
