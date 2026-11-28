"""Determine the real client IP without trusting spoofable headers.

Forwarded headers (X-Forwarded-For etc.) can be set by anyone, so they are
only used when PROXY_MODE says the request really came through a proxy we
trust:

none (default)
    Ignore every forwarded header; use the TCP peer address. A client cannot
    change what is recorded by sending X-Forwarded-For.

trusted_proxies
    Only when the TCP peer is in TRUSTED_PROXIES, walk X-Forwarded-For from
    right to left, skipping trusted proxies, and return the first untrusted
    address. Entries a client prepends on the left are never reached.

vercel
    The FastAPI function is reachable only through Vercel's edge, which sets
    x-vercel-forwarded-for / x-real-ip to the real client IP and overwrites
    any client-supplied value. The peer address there is an internal platform
    address, so it cannot be listed in TRUSTED_PROXIES; this mode reads the
    Vercel headers instead. Enable it only in the Vercel environment.

Every value is parsed with the ipaddress module; anything invalid is ignored.
"""

import ipaddress
from typing import Iterable, Mapping

from fastapi import Request

from core.config import get_settings

MAX_IP_LENGTH = 45  # longest textual IPv6 (with embedded IPv4)


def parse_ip(value: str | None) -> str | None:
    """Return a normalised IP string, or None if value is not a valid IP."""
    if not value:
        return None
    value = value.strip()
    if not value or len(value) > MAX_IP_LENGTH:
        return None
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


def _is_trusted(ip: str, trusted: Iterable) -> bool:
    addr = ipaddress.ip_address(ip)
    return any(addr.version == net.version and addr in net for net in trusted)


def _header_values(headers: Mapping[str, str], name: str) -> list[str]:
    getlist = getattr(headers, "getlist", None)
    if getlist is not None:
        return list(getlist(name))
    value = headers.get(name)
    return [value] if value else []


def resolve_client_ip(
    headers: Mapping[str, str],
    peer: str | None,
    mode: str,
    trusted_proxies: Iterable = (),
) -> str | None:
    peer_ip = parse_ip(peer)

    if mode == "vercel":
        for name in ("x-vercel-forwarded-for", "x-real-ip"):
            for raw in _header_values(headers, name):
                ip = parse_ip(raw.split(",")[0])
                if ip:
                    return ip
        return peer_ip

    if mode == "trusted_proxies":
        trusted = tuple(trusted_proxies)
        if peer_ip is None or not _is_trusted(peer_ip, trusted):
            return peer_ip  # not from our proxy: forwarded headers are untrusted
        hops = [
            part
            for raw in _header_values(headers, "x-forwarded-for")
            for part in raw.split(",")
        ]
        candidate = peer_ip
        for hop in reversed(hops):
            ip = parse_ip(hop)
            if ip is None:
                break  # malformed entry: stop, keep the last address we could trust
            candidate = ip
            if not _is_trusted(ip, trusted):
                return ip  # first untrusted hop = the real client
        return candidate

    return peer_ip  # mode == "none"


def client_ip(request: Request) -> str | None:
    settings = get_settings()
    peer = request.client.host if request.client else None
    return resolve_client_ip(request.headers, peer, settings.proxy_mode, settings.trusted_proxies)


def user_agent(request: Request, max_length: int = 512) -> str | None:
    ua = request.headers.get("user-agent")
    return ua[:max_length] if ua else None
