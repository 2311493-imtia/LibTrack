"""Application settings read from environment variables.

Secrets are never hard-coded and never have defaults. Settings are validated
when first loaded so a misconfigured deployment fails fast at startup instead
of running with weak security.

Environment variables
---------------------
JWT_SECRET            Signs/verifies access tokens. Required, >= 32 chars.
PASSWORD_PEPPER       Mixed into every password hash. Required, >= 32 chars.
ACCESS_TOKEN_MINUTES  Access-token lifetime, 1-15 (default 15).
REFRESH_TOKEN_DAYS    Refresh-token idle lifetime, 1-30 (default 7).
SESSION_MAX_DAYS      Absolute session lifetime, 1-90 (default 30);
                      must be >= REFRESH_TOKEN_DAYS.
COOKIE_SECURE         'true' (default) or 'false': Secure flag on the refresh
                      cookie. Browsers accept Secure cookies on http://localhost.
CORS_ORIGINS          Optional comma-separated list of exact origins allowed to
                      call the API from another site (e.g. https://app.example.com).
                      Empty (default) = same-origin only, which is all LibTrack
                      needs on Vercel and with the Vite dev proxy. "*" is refused.
PROXY_MODE          How to determine the client IP: none (default),
                      trusted_proxies or vercel. See core/client_ip.py.
TRUSTED_PROXIES       Comma-separated IPs/CIDRs; required when
                      PROXY_MODE=trusted_proxies.
"""

import ipaddress
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Mapping

MAX_ACCESS_TOKEN_MINUTES = 15
MIN_SECRET_LENGTH = 32
DEFAULT_REFRESH_TOKEN_DAYS = 7     # idle lifetime of a refresh token
DEFAULT_SESSION_MAX_DAYS = 30      # absolute lifetime of a login session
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
    refresh_token_days: int = DEFAULT_REFRESH_TOKEN_DAYS
    session_max_days: int = DEFAULT_SESSION_MAX_DAYS
    cookie_secure: bool = True
    cors_origins: tuple = ()

    def __repr__(self) -> str:  # never leak secrets through logs/tracebacks
        return (
            f"Settings(access_token_minutes={self.access_token_minutes}, "
            f"refresh_token_days={self.refresh_token_days}, "
            f"session_max_days={self.session_max_days}, "
            f"cookie_secure={self.cookie_secure}, cors_origins={self.cors_origins!r}, "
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


def _load_days(environ: Mapping[str, str], name: str, default: int, maximum: int) -> int:
    raw = (environ.get(name) or str(default)).strip()
    try:
        days = int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number.") from None
    if not 1 <= days <= maximum:
        raise ConfigError(f"{name} must be between 1 and {maximum}.")
    return days


def _load_session_lifetimes(environ: Mapping[str, str]) -> tuple[int, int]:
    refresh_days = _load_days(environ, "REFRESH_TOKEN_DAYS", DEFAULT_REFRESH_TOKEN_DAYS, 30)
    session_days = _load_days(environ, "SESSION_MAX_DAYS", DEFAULT_SESSION_MAX_DAYS, 90)
    if refresh_days > session_days:
        raise ConfigError("REFRESH_TOKEN_DAYS must not be greater than SESSION_MAX_DAYS.")
    return refresh_days, session_days


def _load_cookie_secure(environ: Mapping[str, str]) -> bool:
    raw = (environ.get("COOKIE_SECURE") or "true").strip().lower()
    if raw not in ("true", "false"):
        raise ConfigError("COOKIE_SECURE must be 'true' or 'false'.")
    return raw == "true"


_ORIGIN_RE = re.compile(r"https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?")


def _load_cors_origins(environ: Mapping[str, str]) -> tuple:
    origins = []
    for part in (environ.get("CORS_ORIGINS") or "").split(","):
        part = part.strip().rstrip("/")
        if not part:
            continue
        if not _ORIGIN_RE.fullmatch(part):
            raise ConfigError("CORS_ORIGINS must list exact origins like https://app.example.com ('*' is not allowed).")
        origins.append(part)
    return tuple(origins)


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if environ is None else environ
    mode, networks = _load_proxy(env)
    refresh_days, session_days = _load_session_lifetimes(env)
    return Settings(
        jwt_secret=require_secret(env, "JWT_SECRET"),
        password_pepper=require_secret(env, "PASSWORD_PEPPER"),
        access_token_minutes=_load_access_minutes(env),
        proxy_mode=mode,
        trusted_proxies=networks,
        refresh_token_days=refresh_days,
        session_max_days=session_days,
        cookie_secure=_load_cookie_secure(env),
        cors_origins=_load_cors_origins(env),
    )


@lru_cache
def get_settings() -> Settings:
    """Settings from the process environment, loaded once and cached."""
    return load_settings()
