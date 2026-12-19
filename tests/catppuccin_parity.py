"""OmaWeb Catppuccin parity.

Fed Omarchy's Catppuccin themes, OmaWeb must rebuild Catppuccin's own palette:
every slot lands exactly (within 3 per channel) except where Omarchy's theme
file names its own color, which OmaWeb keeps so websites match the rest of
the desktop. Reference: catppuccin/palette (vendored, MIT).

Known, deliberate differences:
- mauve is the theme accent (Catppuccin styles use mauve as their accent);
- peach is Omarchy's orange;
- Latte's mantle and crust are Omarchy's own dark_background and
  darker_background.

usage: catppuccin_parity.py <omarchy-path> <omaweb-lib-dir>
"""
import json
import subprocess
import sys
from pathlib import Path

omarchy, lib = Path(sys.argv[1]), sys.argv[2]
sys.path.insert(0, lib)
from omaweb import palette  # noqa: E402

ref = json.loads((Path(__file__).resolve().parent / "catppuccin-palette.json").read_text())

# Largest allowed per-channel error for Omarchy's own choices; anything not
# listed must be exact (3).
BOUND = {
    "mocha": {"peach": 36, "mauve": None},
    "latte": {"peach": 38, "mauve": None, "mantle": 7, "crust": 12},
}
fail = 0


def resolved(theme):
    out = subprocess.run([str(omarchy / "bin" / "omarchy-theme-color"), "--file",
                          str(omarchy / "themes" / theme / "colors.toml"), "--all"],
                         capture_output=True, text=True, check=True).stdout
    return dict(line.split("\t", 1) for line in out.splitlines() if "\t" in line)


def off(a, b):
    a, b = a.lstrip("#"), b.lstrip("#")
    return max(abs(int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) for i in (0, 2, 4))


for flavor, theme, mode in (("mocha", "catppuccin", "dark"), ("latte", "catppuccin-latte", "light")):
    roles = palette.roles_for(resolved(theme), mode)
    for slot, want in ref[flavor].items():
        bound = BOUND[flavor].get(slot, 3)
        if bound is None:
            print(f"ok  {flavor} {slot}: {roles[slot]} (theme accent by design; catppuccin {want})")
            continue
        error = off(roles[slot], want)
        good = error <= bound
        fail |= not good
        print(("ok  " if good else "FAIL ") +
              f"{flavor} {slot}: {roles[slot]} vs catppuccin {want} (off {error}, allowed {bound})")

# A Catppuccin theme with another accent is still Catppuccin; a theme that
# isn't gets the blends, not some flavor's values.
mocha = resolved("catppuccin")
roles = palette.roles_for({**mocha, "accent": "#f38ba8"}, "dark")
good = roles["sky"] == ref["mocha"]["sky"] and roles["mauve"] == "#f38ba8"
fail |= not good
print(("ok  " if good else "FAIL ") + "catppuccin with a red accent keeps Catppuccin's sky")
other = palette.roles_for({**mocha, "red": "#ff0000"}, "dark")
good = palette.catppuccin_flavor({**mocha, "red": "#ff0000"}) is None and other["sky"] != ref["mocha"]["sky"]
fail |= not good
print(("ok  " if good else "FAIL ") + "a theme that isn't Catppuccin gets blends")

sys.exit(fail)
