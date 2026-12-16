"""Verify public HTTPS authentication without changing monitoring/history data."""
import argparse
from datetime import datetime, timezone
import getpass
from http.cookiejar import CookieJar
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="https://uavcnpm.ductruc.site")
    parser.add_argument("--username", default="admin")
    args = parser.parse_args()
    origin = args.url.rstrip("/")
    parsed = urlsplit(origin)
    if parsed.scheme != "https" or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username:
        parser.error("--url must be an HTTPS origin, without credentials, path or query")
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))
    checks = []

    def request(path, data=None, csrf=None, cookie=None):
        headers = {"Origin":origin}
        if data is not None:headers["Content-Type"] = "application/json"
        if csrf:headers["X-CSRF-Token"] = csrf
        if cookie:headers["Cookie"] = cookie
        req = Request(origin + path, data=json.dumps(data).encode() if data is not None else None, headers=headers)
        try:
            response = opener.open(req, timeout=20)
        except HTTPError as error:
            response = error
        with response:
            body = response.read(1024 * 1024)
            try: payload = json.loads(body)
            except (ValueError, UnicodeError): payload = {}
            return response.status, response.headers, payload

    def check(name, success):
        checks.append({"name":name,"status":"PASS" if success else "FAIL"})
        print(f"[{'PASS' if success else 'FAIL'}] {name}", flush=True)
        if not success:raise ValueError("Deployment check failed: " + name)

    try:
        code, _, health = request("/health")
        check("Expected UAV backend reachable over verified HTTPS", code == 200 and health.get("message") == "UAV Weapon Detection Backend is running")
        for path in ("/sessions", "/api/history", "/api/evidence/1/image", "/auth/me", "/openapi.json"):
            code, _, _ = request(path)
            check("Anonymous access blocked: " + path, code == 401)
        password = getpass.getpass("Mat khau Web: ")
        code, headers, payload = request("/auth/login", {"username":args.username,"password":password})
        password = None
        check("Web login", code == 200 and isinstance(payload.get("csrf_token"), str))
        csrf = payload["csrf_token"]
        cookie_header = headers.get("Set-Cookie", "")
        check("Secure, HttpOnly, host-scoped cookie", "__Host-uav_session=" in cookie_header and "Secure" in cookie_header
              and "HttpOnly" in cookie_header and "samesite=strict" in cookie_header.lower() and "domain=" not in cookie_header.lower())
        raw_cookie = cookie_header.split(";",1)[0]
        check("HSTS response", "max-age=" in headers.get("Strict-Transport-Security", ""))
        code, _, _ = request("/auth/me")
        check("Authenticated session", code == 200)
        code, _, _ = request("/auth/logout", {})
        check("Missing CSRF rejected", code == 403)
        code, _, _ = request("/auth/logout", {}, csrf=csrf)
        check("Logout", code == 200)
        jar.clear()
        code, _, _ = request("/auth/me", cookie=raw_cookie)
        check("Logged-out cookie replay rejected", code == 401)
        success = True
    except (ValueError, URLError, TimeoutError, OSError) as error:
        # Never print response bodies, credentials, session cookies or tokens.
        print("Verification stopped: " + type(error).__name__, file=sys.stderr)
        success = False
    output = ROOT / "runtime/verification/deployment.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"checked_at":datetime.now(timezone.utc).isoformat(), "origin":origin,
                                  "success":success,"checks":checks},indent=2),encoding="utf-8")
    print(f"Report: {output}")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
