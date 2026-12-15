"""Keeps web pages out of the daemon's local API.

The API listens on this computer only, but a browser is on this computer
too: any page the user opens can send it requests. Without a check, a page
could change settings, speak to an agent as the user, or open the state
stream and read the conversations. Three signs give such a request away:

- `Host`: a page that points its own domain name at 127.0.0.1 (DNS
  rebinding) passes for the dashboard in every other way, but the name in
  `Host` is still its own. An address or `localhost` cannot be faked so.
- `Origin`: the browser names the page a POST or a WebSocket comes from.
- `Sec-Fetch-Site`: the browser says it for a GET too, which has no Origin.

Programs (hooks, the MCP server, the desktop shell, the phone app) send none
of the last two and pass. Nothing here replaces a login: a program running as
the user can still call the API.
"""

from __future__ import annotations

import ipaddress
import os
from collections.abc import Mapping
from urllib.parse import urlsplit

# Names the daemon may be reached under besides this computer's own, for
# someone who puts it behind a proxy: "machine.tailnet.ts.net,studio.lan".
ALLOWED_HOSTS_ENV_VAR = "NOISY_STUDIO_ALLOWED_HOSTS"
# Pages a link elsewhere may open. They only show the dashboard; every API
# path, GET or not, answers its own pages alone.
PAGES = frozenset({"/", "/legacy", "/debug", "/logs", "/dictate"})


def _hostname(authority: str) -> str:
    """"127.0.0.1:7765" -> "127.0.0.1"; "" for anything that is not a host."""
    try:
        return (urlsplit(f"//{authority.strip()}").hostname or "").rstrip(".")
    except ValueError:
        return ""


def _is_address(hostname: str) -> bool:
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        return False
    return True


def _is_this_computer(hostname: str) -> bool:
    if hostname == "localhost" or hostname.endswith(".localhost"):
        return True
    return _is_address(hostname) and ipaddress.ip_address(hostname).is_loopback


def _listed_hosts() -> set[str]:
    return {name.strip().lower() for name in os.environ.get(ALLOWED_HOSTS_ENV_VAR, "").split(",") if name.strip()}


def refusal(headers: Mapping[str, str], method: str, path: str) -> str | None:
    """Why this request is refused, or None when it may go on."""
    host = _hostname(headers.get("Host") or "")
    listed = _listed_hosts()
    if headers.get("Host") is not None and not (_is_this_computer(host) or _is_address(host) or host in listed):
        return f"unknown host name; to reach Noisy Studio under it, list it in {ALLOWED_HOSTS_ENV_VAR}"
    origin = headers.get("Origin")
    if origin is not None:
        page = urlsplit(origin).hostname if origin.startswith(("http://", "https://")) else None
        if page is None or not (_is_this_computer(page) or page == host or page in listed):
            return "requests from other web pages are refused"
    if headers.get("Sec-Fetch-Site") == "cross-site":
        opened = method == "GET" and headers.get("Sec-Fetch-Mode") == "navigate" and headers.get("Sec-Fetch-Dest") == "document"
        if not (opened and urlsplit(path).path in PAGES):
            return "requests from other web pages are refused"
    return None
