"""Icon filters for the theme's roles.

Catppuccin's styles recolor icons that are pictures (sprites and masks a
style can't reach with ``color``) with one CSS filter per palette color:
``brightness(0) saturate(100%)`` turns the icon black, then six more
functions take black to the color. Its library ships those chains for its own
four flavors only (``@catppuccin-filters``), so under any other theme such
icons kept Catppuccin's stock tints.

This makes the same chains for the theme's own colors. A role that still has
its flavor's stock color keeps Catppuccin's stock chain, value for value; any
other color is solved: SPSA over the six numbers, the usual way to find them
(after Barrett Sonntag's solver), seeded by the color so the same theme
always builds the same CSS.
"""

from __future__ import annotations

import math
import random
import re
from functools import lru_cache
from pathlib import Path

from . import palette

PREFIX = "brightness(0) saturate(100%)"
_CHAIN = re.compile(
    r"brightness\(0\) saturate\(100%\) invert\(([\d.]+)%\) sepia\(([\d.]+)%\) "
    r"saturate\(([\d.]+)%\) hue-rotate\(([\d.]+)deg\) brightness\(([\d.]+)%\) contrast\(([\d.]+)%\)")
_HEX = re.compile(r"#[0-9a-fA-F]{6}")


# --------------------------------------------------------------------------- the color math

def _clamp(v: float) -> float:
    return 255.0 if v > 255 else 0.0 if v < 0 else v


def _matrix(c: tuple[float, float, float], m: tuple[float, ...]) -> tuple[float, float, float]:
    r, g, b = c
    return (_clamp(r * m[0] + g * m[1] + b * m[2]),
            _clamp(r * m[3] + g * m[4] + b * m[5]),
            _clamp(r * m[6] + g * m[7] + b * m[8]))


def apply(values: list[float] | tuple[float, ...]) -> tuple[float, float, float]:
    """The color six values give black: invert, sepia and saturate in percent,
    hue-rotate in hundredths of a turn, brightness and contrast in percent,
    each as the Filter Effects spec defines it."""
    inv, sep, sat, hue, bri, con = values
    c = (_clamp(inv * 2.55),) * 3
    s = 1 - sep / 100
    c = _matrix(c, (0.393 + 0.607 * s, 0.769 - 0.769 * s, 0.189 - 0.189 * s,
                    0.349 - 0.349 * s, 0.686 + 0.314 * s, 0.168 - 0.168 * s,
                    0.272 - 0.272 * s, 0.534 - 0.534 * s, 0.131 + 0.869 * s))
    s = sat / 100
    c = _matrix(c, (0.213 + 0.787 * s, 0.715 - 0.715 * s, 0.072 - 0.072 * s,
                    0.213 - 0.213 * s, 0.715 + 0.285 * s, 0.072 - 0.072 * s,
                    0.213 - 0.213 * s, 0.715 - 0.715 * s, 0.072 + 0.928 * s))
    a = hue * 3.6 / 180 * math.pi
    sin, cos = math.sin(a), math.cos(a)
    c = _matrix(c, (0.213 + cos * 0.787 - sin * 0.213, 0.715 - cos * 0.715 - sin * 0.715, 0.072 - cos * 0.072 + sin * 0.928,
                    0.213 - cos * 0.213 + sin * 0.143, 0.715 + cos * 0.285 + sin * 0.140, 0.072 - cos * 0.072 - sin * 0.283,
                    0.213 - cos * 0.213 - sin * 0.787, 0.715 - cos * 0.715 + sin * 0.715, 0.072 + cos * 0.928 + sin * 0.072))
    c = tuple(_clamp(x * bri / 100) for x in c)
    shift = (0.5 - 0.5 * con / 100) * 255
    return tuple(_clamp(x * con / 100 + shift) for x in c)  # type: ignore[return-value]


def _hsl(c: tuple[float, float, float]) -> tuple[float, float, float]:
    r, g, b = (x / 255 for x in c)
    top, low = max(r, g, b), min(r, g, b)
    light = (top + low) / 2
    if top == low:
        return (0.0, 0.0, light * 100)
    d = top - low
    sat = d / (2 - top - low) if light > 0.5 else d / (top + low)
    if top == r:
        hue = (g - b) / d + (6 if g < b else 0)
    elif top == g:
        hue = (b - r) / d + 2
    else:
        hue = (r - g) / d + 4
    return (hue / 6 * 100, sat * 100, light * 100)


def _rgb(color: str) -> tuple[float, float, float]:
    h = color.lstrip("#")
    return (float(int(h[0:2], 16)), float(int(h[2:4], 16)), float(int(h[4:6], 16)))


# --------------------------------------------------------------------------- the solver

def _fix(value: float, idx: int) -> float:
    top = 7500.0 if idx == 2 else 200.0 if idx in (4, 5) else 100.0
    if idx == 3:  # the hue goes round
        return value % top
    return 0.0 if value < 0 else top if value > top else value


def _spsa(loss, rng: random.Random, big_a: float, a: tuple[float, ...], c: float,
          start: list[float] | tuple[float, ...], rounds: int) -> tuple[list[float], float]:
    values = list(start)
    best, best_loss = list(values), float("inf")
    deltas, high, low = [0.0] * 6, [0.0] * 6, [0.0] * 6
    for k in range(rounds):
        ck = c / (k + 1) ** (1 / 6)
        for i in range(6):
            deltas[i] = 1.0 if rng.random() > 0.5 else -1.0
            high[i] = values[i] + ck * deltas[i]
            low[i] = values[i] - ck * deltas[i]
        diff = loss(high) - loss(low)
        for i in range(6):
            values[i] = _fix(values[i] - a[i] / (big_a + k + 1) * diff / (2 * ck) * deltas[i], i)
        now = loss(values)
        if now < best_loss:
            best, best_loss = list(values), now
    return best, best_loss


def solve(color: str, *, tries: int = 6, good: float = 1.0) -> tuple[list[float], float]:
    """Six values that take black to ``color`` (#rrggbb), and how far off they
    are: the solver's own distance, RGB plus HSL, where under 1 is a match no
    eye can tell apart."""
    target = _rgb(color)
    target_hsl = _hsl(target)

    def loss(values: list[float]) -> float:
        c = apply(values)
        hsl = _hsl(c)
        return (abs(c[0] - target[0]) + abs(c[1] - target[1]) + abs(c[2] - target[2])
                + abs(hsl[0] - target_hsl[0]) + abs(hsl[1] - target_hsl[1]) + abs(hsl[2] - target_hsl[2]))

    rng = random.Random("omaweb-filter:" + color.lstrip("#").lower())
    best, best_loss = [50.0, 20.0, 3750.0, 50.0, 100.0, 100.0], float("inf")
    for _ in range(tries):
        wide, wide_loss = _spsa(loss, rng, 5, (60, 180, 18000, 600, 1.2, 1.2), 15,
                                (50, 20, 3750, 50, 100, 100), 1000)
        a1 = wide_loss + 1
        values, now = _spsa(loss, rng, wide_loss,
                            (0.25 * a1, 0.25 * a1, a1, 0.25 * a1, 0.2 * a1, 0.2 * a1), 2, wide, 500)
        if now < best_loss:
            best, best_loss = values, now
        if best_loss <= good:
            break
    return best, best_loss


# --------------------------------------------------------------------------- chains

def css(values: list[float] | tuple[float, ...]) -> str:
    inv, sep, sat, hue, bri, con = values
    return (f"{PREFIX} invert({round(inv)}%) sepia({round(sep)}%) saturate({round(sat)}%) "
            f"hue-rotate({round(hue * 3.6)}deg) brightness({round(bri)}%) contrast({round(con)}%)")


@lru_cache(maxsize=512)
def chain(color: str) -> str:
    """The filter chain that paints any icon in ``color`` (#rrggbb)."""
    return css(solve(color.lower())[0])


def rendered(text: str) -> str | None:
    """The color a chain in Catppuccin's shape paints, or None for any other
    text. How the tests check a chain against the color it was made for."""
    m = _CHAIN.fullmatch(text.strip())
    if not m:
        return None
    v = [float(x) for x in m.groups()]
    v[3] /= 3.6
    return "#" + "".join(f"{round(x):02x}" for x in apply(v))


def stock(lib_path: Path) -> dict[str, dict[str, tuple[str, str]]]:
    """Catppuccin's own colors and chains, read from its library:
    flavor -> role -> (color, chain)."""
    try:
        text = lib_path.read_text(encoding="utf-8")
    except OSError:
        return {}

    def table(name: str, value: str) -> dict[str, dict[str, str]]:
        m = re.search(r"^@" + re.escape(name) + r":\s*\{\n(.*?)^\};", text, re.S | re.M)
        out: dict[str, dict[str, str]] = {}
        for line in (m.group(1) if m else "").splitlines():
            row = re.match(r"\s*@([a-z]+):\s*\{(.*)\}", line)
            if row:
                out[row.group(1)] = {k: v.strip() for k, v in re.findall(r"@([a-z0-9]+):\s*(" + value + r");", row.group(2))}
        return out

    colors = table("catppuccin", r"#[0-9a-fA-F]{6}")
    chains = table("catppuccin-filters", r"brightness\(0\)[^;]*")
    return {flavor: {role: (colors[flavor][role].lower(), chains[flavor][role])
                     for role in colors[flavor] if role in chains.get(flavor, {})}
            for flavor in colors}


# Solved chains, by color, kept between builds: the solver is seeded by the
# color, so a color solved once is solved for good. Bump when solve() changes.
_SOLVED_VERSION = 1


def _solved_path() -> Path:
    from . import util
    return util.cache_dir() / "filters.json"


def _solve_many(colors: list[str]) -> dict[str, str]:
    """Chains for colors not solved before: from the cache on disk, the rest
    solved side by side (a few processes; each color takes a third of a
    second alone), then kept."""
    from . import util
    path = _solved_path()
    known = util.read_json(path, {}) or {}
    if known.get("version") != _SOLVED_VERSION:
        known = {"version": _SOLVED_VERSION, "chains": {}}
    chains: dict[str, str] = known.setdefault("chains", {})
    todo = sorted({c for c in colors if c not in chains})
    if todo:
        import concurrent.futures
        import os
        workers = max(1, min(4, (os.cpu_count() or 2) // 2, len(todo)))
        solved: list[str] | None = None
        if workers > 1:
            try:
                with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
                    solved = list(pool.map(chain, todo))
            except (OSError, RuntimeError, concurrent.futures.process.BrokenProcessPool):
                solved = None
        if solved is None:
            solved = [chain(c) for c in todo]
        chains.update(zip(todo, solved))
        try:
            util.write_json(path, known)
        except OSError:
            pass
    return {c: chains[c] for c in colors}


def for_roles(roles: dict[str, str], mode: str, lib_path: Path | None = None) -> dict[str, str]:
    """A chain for each of the 26 roles, or nothing at all when a role has no
    plain color (the styles then keep the library's own chains)."""
    flavor = "latte" if mode == "light" else "mocha"
    own = (stock(lib_path) if lib_path else {}).get(flavor, {})
    colors: dict[str, str] = {}
    for role in palette.ROLE_NAMES:
        color = str(roles.get(role) or "").lower()
        if not _HEX.fullmatch(color):
            return {}
        colors[role] = color
    stock_chain = {role: own[role][1] for role, color in colors.items()
                   if own.get(role, ("",))[0] == color}
    solved = _solve_many([c for r, c in colors.items() if r not in stock_chain])
    return {role: stock_chain.get(role) or solved[color] for role, color in colors.items()}
