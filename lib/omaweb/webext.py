"""Install the OmaWeb extension into Chromium-family browsers.

This follows how Omarchy ships its own browser extensions:

  - The extension is packed into a .crx with a key made once on this machine,
    and force-installed through each browser's enterprise policy directory
    (ExtensionInstallForcelist pointing at an updates.xml). Branded Chrome
    ignores --load-extension since Chrome 137, and policy works the same in
    Chrome, Chromium, Brave and Edge.
  - The policy is machine-wide, so what it points at is too: the .crx and
    updates.xml are built in the user's home and then installed root-owned
    into /usr/local/share/omaweb, from a terminal with sudo. The desktop
    account can't change the extension other profiles or accounts load; a
    new build (only an OmaWeb update makes one: Dark Reader is pinned) waits
    there until it's installed the same way.
  - A browser updates an extension from the address inside the installed copy,
    not the one in the policy. Before 1.7.58 that address was in the home, so
    since 1.7.59 the extension has a new key, and with it a new id: once the
    policy names the new id, browsers drop the old extension and install this
    one from the system copy. The old key goes when no policy needs it.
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
    return root() / "system-key.pem"


def old_key_path() -> Path:
    """The key up to 1.7.58: its extension may update from the home."""
    return root() / "key.pem"


def unpacked_dir() -> Path:
    return root() / "OmaWeb"


def crx_path() -> Path:
    return root() / "OmaWeb.crx"


def updates_path() -> Path:
    return root() / "updates.xml"


# Where the browsers read the extension from: root-owned, installed by sudo.
STAGE_DIR = Path("/usr/local/share/omaweb")


def staged_crx() -> Path:
    return STAGE_DIR / "OmaWeb.crx"


def staged_updates() -> Path:
    return STAGE_DIR / "updates.xml"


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


def _public_der(key: Path) -> bytes:
    out = subprocess.run(
        ["openssl", "rsa", "-in", str(key), "-pubout", "-outform", "DER"],
        check=True, capture_output=True, timeout=30,
    )
    return out.stdout


def public_der() -> bytes:
    return _public_der(ensure_key())


def _id_of(key: Path) -> str | None:
    if not key.exists():
        return None
    digest = hashlib.sha256(_public_der(key)).hexdigest()[:32]
    return digest.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))


def extension_id() -> str | None:
    return _id_of(key_path())


def old_extension_id() -> str | None:
    """The id browsers may still run until the policy names the new one."""
    return _id_of(old_key_path())


def _manifest(version: str) -> dict[str, Any]:
    manifest = json.loads((source_dir() / "manifest.json").read_text(encoding="utf-8"))
    manifest["version"] = version
    manifest["key"] = base64.b64encode(public_der()).decode("ascii")
    # Without it, Chrome checks the Web Store for updates of a policy-installed
    # extension, finds nothing, and keeps the first version it installed.
    manifest["update_url"] = f"file://{staged_updates()}"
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
        files["darkreader.js"], _patched = reader.packed_script()
        license_file = reader.root() / "LICENSE"
        if license_file.exists():
            files["darkreader.LICENSE"] = license_file.read_bytes()
    fingerprint = hashlib.sha256(
        util.VERSION.encode() + public_der() + (source_dir() / "manifest.json").read_bytes()
        + b"".join(k.encode() + v for k, v in sorted(files.items()))).hexdigest()
    stamp = root() / "build.sha256"
    fresh = (stamp.exists() and stamp.read_text().strip() == fingerprint
             and crx_path().exists() and updates_path().exists())
    # The browser only takes a build with a higher version, so every new
    # build adds one to a fourth number: 1.2.0.1, 1.2.0.2, ... A plugin
    # release starts a higher base, which still sorts above.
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
            f"    <updatecheck codebase='file://{staged_crx()}' version='{manifest['version']}' />\n"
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


def stage_state() -> str:
    """Is the root-owned copy the browsers read the build made here?"""
    if not crx_path().exists() or not updates_path().exists():
        return "not built"
    try:
        if not staged_crx().exists() or not staged_updates().exists():
            return "missing"
        same = (staged_crx().read_bytes() == crx_path().read_bytes()
                and staged_updates().read_bytes() == updates_path().read_bytes())
    except OSError:
        return "unreadable"
    if not same:
        return "outdated"
    st = STAGE_DIR.stat()
    return "current" if st.st_uid == 0 and not st.st_mode & 0o022 else "not root's"


def stage(*, interactive: bool) -> dict[str, Any]:
    """Install the build root-owned where the policy points (sudo)."""
    state = stage_state()
    if state in ("current", "not built"):
        return {"dir": str(STAGE_DIR), "state": state}
    # The .crx first, then the updates.xml that names it: a browser never
    # reads an updates.xml whose .crx isn't there yet.
    ok = (_sudo(["install", "-d", "-m", "0755", "-o", "root", "-g", "root", str(STAGE_DIR)],
                interactive=interactive)
          and _sudo(["install", "-m", "0644", "-o", "root", "-g", "root",
                     str(crx_path()), str(staged_crx())], interactive=interactive)
          and _sudo(["install", "-m", "0644", "-o", "root", "-g", "root",
                     str(updates_path()), str(staged_updates())], interactive=interactive))
    return {"dir": str(STAGE_DIR), "state": "installed" if ok else f"{state} (needs sudo)"}


def policy_json() -> str:
    entry = f"{extension_id()};file://{staged_updates()}"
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
    """Run one system command as root, only when someone is at a terminal to
    give sudo its password. Without one, nothing is tried: OmaWeb never asks
    sudo for anything in the background."""
    if not interactive:
        return False
    return subprocess.run(["sudo", *args]).returncode == 0


def install_policy(browsers: list[str], *, interactive: bool) -> list[dict[str, Any]]:
    """Install the build root-owned, then write the force-install policy
    where it is missing or stale (root)."""
    rows = [stage(interactive=interactive)]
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
    retire_old_key()
    return rows


def retire_old_key() -> bool:
    """Forget the pre-1.7.59 key once every policy names the new id. Until
    then the native host still answers the old extension, so sites stay themed
    while the new one waits for sudo."""
    if not old_key_path().exists() or stage_state() != "current":
        return False
    written = [d for d in dict.fromkeys(POLICY_DIRS.values()) if (d / POLICY_FILE).exists()]
    if not written or any(policy_state(d) != "current" for d in written):
        return False
    old_key_path().unlink()
    return True


def remove_policy(*, interactive: bool) -> list[dict[str, Any]]:
    rows = []
    if STAGE_DIR.exists():
        ok = _sudo(["rm", "-rf", "--", str(STAGE_DIR)], interactive=interactive)
        rows.append({"dir": str(STAGE_DIR), "state": "removed" if ok else "left (needs sudo)"})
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
    ids = [i for i in (extension_id(), old_extension_id()) if i]
    body = json.dumps({
        "name": HOST_NAME,
        "description": "OmaWeb: serves compiled userstyles to the OmaWeb extension",
        "path": str(util.plugin_dir() / "bin" / "omaweb-host"),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{i}/" for i in ids],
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


def status() -> dict[str, Any]:
    browsers = browser.detect()
    return {
        "id": extension_id(),
        "crx": str(crx_path()) if crx_path().exists() else None,
        "staged": stage_state(),
        "browsers": [
            {
                "browser": name,
                "policy": policy_state(POLICY_DIRS[name]) if name in POLICY_DIRS else "unsupported",
                "host": any(p.exists() for p in host_manifest_paths([name])),
                "installed": installed_in_profile(name),
            }
            for name in browsers
        ],
    }


def remove_files() -> None:
    if root().exists():
        shutil.rmtree(root())
