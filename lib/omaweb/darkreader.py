"""Site patterns and colors for OmaWeb's own reader (Dark Reader's engine).

``reader.py`` uses these to tell the engine where it may paint (sites the
user keeps unthemed, from ``user_patterns``) and in which colors
(``_scheme``, from the active theme's roles), and the CLI uses
``normalize_pattern`` and ``site_patterns`` for ``omaweb darkreader take /
restore / unthemed``. OmaWeb no longer writes settings for the separate Dark
Reader extension.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse


# Dark Reader's own defaults, used for the scheme that the active theme does
# not provide.  They only matter if the user flips Dark Reader's light/dark
# switch by hand.
DEFAULT_DARK_BACKGROUND = "#181a1b"
DEFAULT_DARK_TEXT = "#e8e6e3"
DEFAULT_LIGHT_BACKGROUND = "#dcdad7"
DEFAULT_LIGHT_TEXT = "#181a1b"


# --------------------------------------------------------------------------- matches

def _host(value: Any) -> str:
    """A bare lowercase host from a Stylus ``domain`` match."""
    text = str(value or "").strip().lower()
    if not text:
        return ""
    if "://" in text:
        text = urlparse(text).hostname or ""
    else:
        text = text.split("/", 1)[0]
    text = text.split("@")[-1].split(":")[0].strip(".")
    if text.startswith("*."):
        text = text[2:]
    return text


def _url_pattern(value: Any) -> str:
    """A Dark Reader ``host/path`` pattern from a Stylus URL or prefix match.

    Keeping the path means a style that only themes ``go.dev/tour`` does not
    switch Dark Reader off for the rest of ``go.dev``.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    if "://" in text:
        parsed = urlparse(text)
        host = (parsed.hostname or "").lower().strip(".")
        path = parsed.path or ""
    else:
        text = text.lstrip("/")
        host, _, rest = text.partition("/")
        host = host.split("@")[-1].split(":")[0].strip(".")
        path = f"/{rest}" if rest else ""
    if not host:
        return ""
    if host.startswith("*."):
        host = host[2:]
    path = path.rstrip("/")
    return host + path


def _regexp_pattern(value: Any) -> str:
    """Wrap a Stylus regexp as a Dark Reader ``/regexp/`` site pattern."""
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith("/") and text.endswith("/") and len(text) > 2:
        return text
    return f"/{text}/"


def normalize_pattern(value: Any) -> str:
    """A Dark Reader site pattern from a URL, host or ``/regexp/``.

    Bare ``host/path`` values keep their path, matching how coverage patterns
    are written.  A user-supplied regexp is passed through unchanged.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith("/") and text.endswith("/") and len(text) > 2:
        return text
    return _url_pattern(text)


def site_patterns(matches: list[dict[str, Any]] | None) -> list[str]:
    """Dark Reader site patterns for a block's Stylus match rules."""
    patterns: list[str] = []
    for match in matches or []:
        if not isinstance(match, dict):
            continue
        kind = str(match.get("type") or "")
        value = match.get("value")
        if kind == "domain":
            pattern = _host(value)
        elif kind in ("url", "prefix"):
            pattern = _url_pattern(value)
        elif kind == "regexp":
            pattern = _regexp_pattern(value)
        else:
            pattern = ""
        if pattern and pattern not in patterns:
            patterns.append(pattern)
    return patterns


# --------------------------------------------------------------------------- settings

def _scheme(theme: dict[str, Any]) -> dict[str, Any]:
    """Dark Reader colours for the active theme.

    ``mode`` 1 uses the dark scheme, ``mode`` 0 the light scheme.  The other
    scheme is filled with Dark Reader's stock colours so a manual light/dark
    switch still looks sane.
    """
    roles = theme.get("roles") or {}
    mode = str(theme.get("mode") or "dark").lower()
    base = roles.get("base") or (
        DEFAULT_LIGHT_BACKGROUND if mode == "light" else DEFAULT_DARK_BACKGROUND
    )
    text = roles.get("text") or (
        DEFAULT_LIGHT_TEXT if mode == "light" else DEFAULT_DARK_TEXT
    )
    selection = roles.get("muted") or roles.get("surface2") or "#585b70"
    scrollbar = roles.get("surface1") or ""
    if mode == "light":
        dark_background, dark_text = DEFAULT_DARK_BACKGROUND, DEFAULT_DARK_TEXT
        light_background, light_text = base, text
    else:
        dark_background, dark_text = base, text
        light_background, light_text = DEFAULT_LIGHT_BACKGROUND, DEFAULT_LIGHT_TEXT
    return {
        "mode": 0 if mode == "light" else 1,
        "darkSchemeBackgroundColor": dark_background,
        "darkSchemeTextColor": dark_text,
        "lightSchemeBackgroundColor": light_background,
        "lightSchemeTextColor": light_text,
        "selectionColor": selection,
        "scrollbarColor": scrollbar,
    }


def user_patterns(cfg: dict[str, Any] | None) -> list[str]:
    """Sites the user explicitly wants left unthemed.

    These are persisted in OmaWeb's config and merged into ``disabledFor``, so
    a Dark Reader settings import does not wipe them.
    """
    if not isinstance(cfg, dict):
        return []
    patterns: list[str] = []
    for value in (cfg.get("darkreader") or {}).get("unthemed") or []:
        pattern = normalize_pattern(value)
        if pattern and pattern not in patterns:
            patterns.append(pattern)
    return patterns
