"""Security settings and standard-library password/session primitives."""
from dataclasses import dataclass
from functools import lru_cache
import base64
import hashlib
import hmac
import ipaddress
import os
import re
import secrets
from urllib.parse import urlsplit

from backend.config import PROJECT_ROOT  # Loads .env without overriding the shell.


@dataclass(frozen=True)
class SecuritySettings:
    environment: str
    public_origin: str
    allowed_hosts: tuple[str, ...]
    secure_cookie: bool
    session_hours: int
    idle_minutes: int
    api_docs: bool
    trusted_proxies: tuple[str, ...]

    @property
    def cookie_name(self):
        return "__Host-uav_session" if self.secure_cookie else "uav_session"


@lru_cache(maxsize=1)
def security_settings():
    environment = os.getenv("UAV_ENV", "development").lower()
    if environment not in {"development", "production", "test"}:
        raise ValueError("UAV_ENV must be development, production or test")
    production = environment == "production"
    origin = os.getenv("UAV_PUBLIC_ORIGIN", "").rstrip("/")
    if not origin:
        if production:
            raise ValueError("Production requires UAV_PUBLIC_ORIGIN=https://your-domain")
        origin = "http://127.0.0.1:" + os.getenv("UAV_PORT", "8003")
    parsed = urlsplit(origin)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username
            or parsed.password or parsed.path or parsed.query or parsed.fragment):
        raise ValueError("UAV_PUBLIC_ORIGIN must contain only scheme, hostname and optional port")
    if production and parsed.scheme != "https":
        raise ValueError("Production requires a public HTTPS origin")
    secure = os.getenv("UAV_COOKIE_SECURE", "true" if production else "false").lower()
    if secure not in {"true", "false"} or (production and secure != "true"):
        raise ValueError("Production requires UAV_COOKIE_SECURE=true")
    defaults = parsed.hostname if production else parsed.hostname + ",127.0.0.1,localhost"
    hosts = tuple(dict.fromkeys(x.strip().lower() for x in os.getenv("UAV_ALLOWED_HOSTS", defaults).split(",") if x.strip()))
    if not hosts or any("*" in host or not re.fullmatch(r"[a-z0-9.-]+", host) for host in hosts):
        raise ValueError("UAV_ALLOWED_HOSTS requires explicit hostnames; wildcards are not allowed")
    if parsed.hostname.lower() not in hosts:
        raise ValueError("Public hostname must be in UAV_ALLOWED_HOSTS")
    hours = int(os.getenv("UAV_SESSION_HOURS", "8"))
    idle = int(os.getenv("UAV_SESSION_IDLE_MINUTES", "30"))
    if not 1 <= hours <= 24 or not 1 <= idle <= 120:
        raise ValueError("Session limits must be 1-24 hours and 1-120 idle minutes")
    proxies = tuple(x.strip() for x in os.getenv("UAV_TRUSTED_PROXY_IPS", "127.0.0.1,::1").split(",") if x.strip())
    for proxy in proxies:
        ipaddress.ip_address(proxy)  # No '*' or arbitrary network may become trusted.
    return SecuritySettings(environment, origin, hosts, secure == "true", hours, idle,
                            os.getenv("UAV_ENABLE_API_DOCS", "false" if production else "true").lower() == "true", proxies)


def normalize_username(username):
    value = str(username).strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{1,63}", value):
        raise ValueError("Username must be 2-64 ASCII letters, digits, dots, underscores or hyphens")
    return value


def validate_password(password):
    if not isinstance(password, str) or not 12 <= len(password) <= 128 or "\x00" in password:
        raise ValueError("Password must contain 12-128 characters")


def _derive(password, salt):
    # OWASP's 32 MiB scrypt profile, with higher CPU cost for this memory budget.
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**15, r=8, p=3,
                          maxmem=128 * 1024 * 1024, dklen=64)


def hash_password(password):
    validate_password(password)
    salt = secrets.token_bytes(16)
    return "scrypt$32768$8$3$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(_derive(password, salt)).decode()


def verify_password(password, encoded):
    if not isinstance(password, str) or len(password) > 128 or "\x00" in password:
        return False
    try:
        algorithm, n, r, p, salt, expected = encoded.split("$")
        if (algorithm, n, r, p) != ("scrypt", "32768", "8", "3"):
            return False
        salt = base64.b64decode(salt, validate=True)
        expected = base64.b64decode(expected, validate=True)
        if len(salt) != 16 or len(expected) != 64:
            return False
        return hmac.compare_digest(_derive(password, salt), expected)
    except (ValueError, TypeError):
        return False


def dummy_password_check(password):
    _derive(password, b"uav-dummy-salt-1")  # Same work for an unknown username.


def token_hash(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def csrf_token(token):
    return hmac.new(token.encode("ascii"), b"uav-csrf-v1", hashlib.sha256).hexdigest()


def valid_token(token):
    return isinstance(token, str) and re.fullmatch(r"[A-Za-z0-9_-]{43}", token) is not None


def client_ip(request):
    peer = request.client.host if request.client else "unknown"
    if peer in security_settings().trusted_proxies:
        # Caddy overwrites this header with Cloudflare's CF-Connecting-IP.
        forwarded = request.headers.get("x-uav-client-ip", "")
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return peer
