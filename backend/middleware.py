"""Deny-by-default authentication, CSRF, host checks and security headers."""
import hmac
import logging
import time
from urllib.parse import urlsplit
from uuid import uuid4

import psycopg
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse

from backend.database.postgres_connection import DatabaseNotConfigured
from backend.security import csrf_token, security_settings
from backend.services.auth_service import auth_service

logger = logging.getLogger("uav.backend")
PUBLIC = {"/health", "/login", "/web/login.html", "/web/login.js", "/web/login.css", "/auth/login"}
SAFE = {"GET", "HEAD", "OPTIONS"}


class SecurityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        settings = security_settings()
        state = scope.setdefault("state", {})
        state["request_id"] = uuid4().hex
        request = Request(scope, receive=receive)
        path, method = scope["path"], scope["method"]
        started = time.monotonic()
        status = 500

        async def secured_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = state["request_id"]
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "same-origin"
                headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                headers["Cache-Control"] = "no-store, no-transform"
                script = "'self'"
                if settings.api_docs and path in {"/docs", "/redoc", "/docs/oauth2-redirect"}:
                    script += " 'unsafe-inline' https://cdn.jsdelivr.net"
                headers["Content-Security-Policy"] = (
                    "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'; "
                    "form-action 'self'; script-src " + script + "; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                    "img-src 'self' data: blob:; connect-src 'self'; font-src 'self' https://cdn.jsdelivr.net"
                )
                if settings.secure_cookie:
                    headers["Strict-Transport-Security"] = "max-age=31536000"
            await send(message)

        async def reject(code, detail):
            return await JSONResponse({"detail": detail, "request_id": state["request_id"]}, status_code=code)(scope, receive, secured_send)

        try:
            try:
                host_header = request.headers.get("host", "")
                parsed_host = urlsplit("//" + host_header)
                host = parsed_host.hostname
                parsed_host.port  # Reject malformed port numbers as well.
                if (not host or host.lower() not in settings.allowed_hosts or "@" in host_header
                        or parsed_host.path or parsed_host.query or parsed_host.fragment
                        or any(char.isspace() for char in host_header)):
                    return await reject(400, "Invalid host")
            except ValueError:
                return await reject(400, "Invalid host")
            if settings.environment == "production":
                # The origin is loopback-only; Cloudflare terminates public TLS.
                scope["scheme"] = "https"
            if path in PUBLIC:
                if path == "/auth/login" and method != "POST":
                    return await reject(405, "Method not allowed")
                if path == "/auth/login" and request.headers.get("origin") != settings.public_origin:
                    return await reject(403, "Invalid request origin")
                return await self.app(scope, receive, secured_send)

            raw = request.cookies.get(settings.cookie_name)
            try:
                user = await run_in_threadpool(auth_service.authenticate, raw)
            except (DatabaseNotConfigured, psycopg.Error):
                return await reject(503, "Authentication service unavailable. Check PostgreSQL/schema.")
            if user is None:
                if method in {"GET", "HEAD"} and (path == "/" or path == "/web" or path.startswith("/web/")):
                    return await RedirectResponse("/login", status_code=303)(scope, receive, secured_send)
                return await reject(401, "Authentication required")
            state["user"], state["auth_token_hash"] = user, user["token_hash"]
            if path.startswith("/videos/") and path.endswith("/monitor"):
                if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
                    return await reject(403, "Monitoring must be opened from the application")
            if method not in SAFE:
                origin = request.headers.get("origin")
                if origin is not None and origin != settings.public_origin:
                    return await reject(403, "Invalid request origin")
                supplied = request.headers.get("x-csrf-token", "")
                if not hmac.compare_digest(supplied.encode("utf-8"), csrf_token(raw).encode("ascii")):
                    return await reject(403, "CSRF token missing or invalid")
            if user["role"] == "viewer" and not path.startswith("/auth/"):
                if method not in SAFE or path.startswith("/videos/"):
                    return await reject(403, "This action requires an operator account")
            return await self.app(scope, receive, secured_send)
        finally:
            logger.info("%s %s status=%s user_id=%s duration_ms=%.1f request_id=%s",
                        method, path, status, state.get("user", {}).get("user_id", "anonymous"),
                        (time.monotonic() - started) * 1000, state["request_id"])
