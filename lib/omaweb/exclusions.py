"""Pages that OmaWeb must never theme, even when Catppuccin has a style.

Omarchy ships a signed WhatsApp Slim extension that makes WhatsApp Web follow
the system theme and collapse the chat list in narrow windows.  A Catppuccin
userstyle or Dark Reader sitting on top of that fights it: WhatsApp's chat
surface churns its DOM, the slim layout breaks, and the result is unreadable.
So WhatsApp Web is excluded from both engines by construction, not by a user
toggle.

The exclusion is host-based rather than style-name-based: if upstream renames
the style, the check still applies.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

# Omarchy (WhatsApp Slim) owns these pages; do not paint them twice.
HARD_UNTHEMED_HOSTS = frozenset({
    "whatsapp.com",
    "web.whatsapp.com",
})

HARD_UNTHEMED_REASON = (
    "hard-excluded: Omarchy WhatsApp Slim owns WhatsApp Web"
)


def _host_from_match(match: dict[str, Any]) -> str:
    kind = str(match.get("type") or "")
    value = str(match.get("value") or "").strip().lower()
    if not value:
        return ""
    if kind == "domain":
        return value.split("/", 1)[0].split(":", 1)[0].strip(".")
    if kind in {"url", "prefix"}:
        try:
            host = urlparse(value).hostname or ""
        except ValueError:
            return ""
        return host.lower().strip(".")
    return ""


def _covered(host: str) -> bool:
    host = host.lower().strip(".")
    return any(host == blocked or host.endswith("." + blocked)
               for blocked in HARD_UNTHEMED_HOSTS)


def reason_for_entry(entry: dict[str, Any], *, extract_blocks) -> str | None:
    """Return a skip reason when every selector target is hard-excluded.

    ``extract_blocks`` is injected so this module does not import the LESS
    machinery at import time (and stays testable on its own).
    """
    source = entry.get("source")
    if not isinstance(source, str) or not source.strip():
        return None
    blocks, _global = extract_blocks(source)
    hosts = [_host_from_match(match)
             for block in blocks for match in block.get("matches") or []]
    hosts = [host for host in hosts if host]
    if hosts and all(_covered(host) for host in hosts):
        return HARD_UNTHEMED_REASON
    return None


def disabled_patterns() -> list[str]:
    """Dark Reader patterns for the hard-excluded hosts."""
    return sorted(HARD_UNTHEMED_HOSTS)
