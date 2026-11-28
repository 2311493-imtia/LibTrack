"""Client IP resolution: forwarded headers are trusted only per PROXY_MODE."""

import ipaddress

import pytest

from core.config import ConfigError, load_settings
from core.client_ip import parse_ip, resolve_client_ip

TRUSTED = (ipaddress.ip_network("10.0.0.0/8"), ipaddress.ip_network("192.0.2.1/32"))
SPOOF = "6.6.6.6"


# --- none (default) -------------------------------------------------------------

def test_none_mode_ignores_forwarded_headers():
    headers = {"x-forwarded-for": SPOOF, "x-real-ip": SPOOF, "x-vercel-forwarded-for": SPOOF}
    assert resolve_client_ip(headers, "198.51.100.7", "none") == "198.51.100.7"


def test_none_mode_non_ip_peer_is_none():
    assert resolve_client_ip({"x-forwarded-for": SPOOF}, "testclient", "none") is None


# --- trusted_proxies --------------------------------------------------------------

def test_untrusted_peer_headers_ignored():
    headers = {"x-forwarded-for": SPOOF}
    assert resolve_client_ip(headers, "198.51.100.7", "trusted_proxies", TRUSTED) == "198.51.100.7"


def test_trusted_peer_uses_forwarded_client():
    headers = {"x-forwarded-for": "203.0.113.5"}
    assert resolve_client_ip(headers, "10.1.2.3", "trusted_proxies", TRUSTED) == "203.0.113.5"


def test_right_to_left_ignores_client_prepended_spoof():
    # Client sent "X-Forwarded-For: 6.6.6.6"; the proxy appended the real address.
    headers = {"x-forwarded-for": f"{SPOOF}, 203.0.113.5"}
    assert resolve_client_ip(headers, "10.1.2.3", "trusted_proxies", TRUSTED) == "203.0.113.5"


def test_skips_chain_of_trusted_proxies():
    headers = {"x-forwarded-for": f"{SPOOF}, 203.0.113.5, 10.9.9.9, 192.0.2.1"}
    assert resolve_client_ip(headers, "10.1.2.3", "trusted_proxies", TRUSTED) == "203.0.113.5"


def test_cidr_and_single_ip_trust():
    headers = {"x-forwarded-for": "203.0.113.5"}
    assert resolve_client_ip(headers, "192.0.2.1", "trusted_proxies", TRUSTED) == "203.0.113.5"
    assert resolve_client_ip(headers, "192.0.2.2", "trusted_proxies", TRUSTED) == "192.0.2.2"


def test_malformed_hop_stops_walk():
    headers = {"x-forwarded-for": f"{SPOOF}, not-an-ip, 10.9.9.9"}
    assert resolve_client_ip(headers, "10.1.2.3", "trusted_proxies", TRUSTED) == "10.9.9.9"


def test_ipv6_supported():
    headers = {"x-forwarded-for": "2001:db8::1"}
    assert resolve_client_ip(headers, "10.1.2.3", "trusted_proxies", TRUSTED) == "2001:db8::1"


# --- vercel -----------------------------------------------------------------------

def test_vercel_mode_prefers_vercel_header():
    headers = {"x-vercel-forwarded-for": "203.0.113.9", "x-real-ip": "203.0.113.8",
               "x-forwarded-for": SPOOF}
    assert resolve_client_ip(headers, "127.0.0.1", "vercel") == "203.0.113.9"


def test_vercel_mode_falls_back_to_real_ip_then_peer():
    assert resolve_client_ip({"x-real-ip": "203.0.113.8"}, "127.0.0.1", "vercel") == "203.0.113.8"
    assert resolve_client_ip({}, "127.0.0.1", "vercel") == "127.0.0.1"


def test_vercel_mode_never_uses_plain_x_forwarded_for():
    assert resolve_client_ip({"x-forwarded-for": SPOOF}, "127.0.0.1", "vercel") == "127.0.0.1"


def test_vercel_mode_invalid_header_skipped():
    headers = {"x-vercel-forwarded-for": "garbage", "x-real-ip": "203.0.113.8"}
    assert resolve_client_ip(headers, "127.0.0.1", "vercel") == "203.0.113.8"


# --- parsing / config -------------------------------------------------------------

@pytest.mark.parametrize("value", ["", "   ", "999.1.1.1", "abc", "1" * 46, None, "1.2.3.4; drop"])
def test_parse_ip_rejects_invalid(value):
    assert parse_ip(value) is None


def test_parse_ip_normalises():
    assert parse_ip(" 2001:DB8:0:0::1 ") == "2001:db8::1"


BASE = {"JWT_SECRET": "j" * 40, "PASSWORD_PEPPER": "p" * 40}


def test_config_invalid_proxy_mode():
    with pytest.raises(ConfigError):
        load_settings({**BASE, "PROXY_MODE": "trust_everyone"})


def test_config_trusted_proxies_required_in_that_mode():
    with pytest.raises(ConfigError):
        load_settings({**BASE, "PROXY_MODE": "trusted_proxies"})


def test_config_invalid_trusted_proxy_entry():
    with pytest.raises(ConfigError):
        load_settings({**BASE, "PROXY_MODE": "trusted_proxies", "TRUSTED_PROXIES": "10.0.0.0/8, nope"})


def test_config_default_mode_is_none():
    assert load_settings(BASE).proxy_mode == "none"
