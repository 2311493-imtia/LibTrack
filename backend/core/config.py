"""Application settings read from environment variables.

Secrets are never hard-coded and never have defaults. Settings are validated
when first loaded so a misconfigured deployment fails fast at startup instead
of running with weak security.

Environment variables
---------------------
JWT_SECRET            Signs/verifies access tokens. Required, >= 32 chars.
PASSWORD_PEPPER       Mixed into every password hash. Required, >= 32 chars.
ACCESS_TOKEN_MINUTES  Access-token lifetime, 1-15 (default 15).
PROXY_MODE            How to determine the client IP: none (default),
                      trusted_proxies or vercel. See core/client_ip.py.
TRUSTED_PROXIES       Comma-separated IPs/CIDRs; required when
                      PROXY_MODE=trusted_proxies.
"""

import ipaddress
import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Mapping

MAX_ACCESS_TOKEN_MINUTES = 15
MIN_SECRET_LENGTH = 32
PROXY_MODES = ("none", "trusted_proxies", "vercel")

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "libtrack"


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid.

    Messages name the variable but never include its value.
    """


@dataclass(frozen=True)
class Settings:
    jwt_secret: str
    password_pepper: str
    access_token_minutes: int
    proxy_mode: str
    trusted_proxies: tuple  # tuple[ipaddress.IPv4Network | IPv6Network, ...]

    def __repr__(self) -> str:  # never leak secrets through logs/tracebacks
        return (
            f"Settings(access_token_minutes={self.access_token_minutes}, "
            f"proxy_mode={self.proxy_mode!r}, trusted_proxies={self.trusted_proxies!r}, "
            "jwt_secret=<hidden>, password_pepper=<hidden>)"
        )


def require_secret(environ: Mapping[str, str], name: str) -> str:
    value = environ.get(name) or ""
    if not value:
        raise ConfigError(f"{name} is not set.")
    if len(value) < MIN_SECRET_LENGTH:
        raise ConfigError(f"{name} must be at least {MIN_SECRET_LENGTH} characters long.")
    return value


def load_pepper(environ: Mapping[str, str]) -> str:
    """Load only PASSWORD_PEPPER (used by CLI scripts that don't need JWT)."""
    return require_secret(environ, "PASSWORD_PEPPER")


def _load_access_minutes(environ: Mapping[str, str]) -> int:
    raw = (environ.get("ACCESS_TOKEN_MINUTES") or str(MAX_ACCESS_TOKEN_MINUTES)).strip()
    try:
        minutes = int(raw)
    except ValueError:
        raise ConfigError("ACCESS_TOKEN_MINUTES must be a whole number.") from None
    if not 1 <= minutes <= MAX_ACCESS_TOKEN_MINUTES:
        raise ConfigError(
            f"ACCESS_TOKEN_MINUTES must be between 1 and {MAX_ACCESS_TOKEN_MINUTES}."
        )
    return minutes


def _load_proxy(environ: Mapping[str, str]) -> tuple[str, tuple]:
    mode = (environ.get("PROXY_MODE") or "none").strip().lower()
    if mode not in PROXY_MODES:
        raise ConfigError(f"PROXY_MODE must be one of: {', '.join(PROXY_MODES)}.")

    networks = []
    for part in (environ.get("TRUSTED_PROXIES") or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            networks.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            raise ConfigError("TRUSTED_PROXIES contains an invalid IP address or CIDR.") from None

    if mode == "trusted_proxies" and not networks:
        raise ConfigError("TRUSTED_PROXIES must be set when PROXY_MODE=trusted_proxies.")
    return mode, tuple(networks)


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if environ is None else environ
    mode, networks = _load_proxy(env)
    return Settings(
        jwt_secret=require_secret(env, "JWT_SECRET"),
        password_pepper=require_secret(env, "PASSWORD_PEPPER"),
        access_token_minutes=_load_access_minutes(env),
        proxy_mode=mode,
        trusted_proxies=networks,
    )


@lru_cache
def get_settings() -> Settings:
    """Settings from the process environment, loaded once and cached."""
    return load_settings()
