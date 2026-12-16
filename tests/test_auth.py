"""Authentication, authorization, CSRF and revocation against real PostgreSQL."""
import os
import unittest
from unittest.mock import patch
from pathlib import Path

import psycopg
from fastapi.testclient import TestClient

from backend.database.postgres_connection import get_pg_connection
from backend.main_pg import app
from backend.security import (csrf_token, hash_password, normalize_username, security_settings,
                              token_hash, verify_password, client_ip)
from starlette.requests import Request
from backend.services.auth_service import AuthError, AuthService, auth_service
from backend.services.video_service_pg import video_service
from backend.services.evidence_service import evidence_service
from tests.auth_helpers import TEST_PASSWORD, ensure_user, sign_in
from tests.test_backend import FakeCapture, DETECTION


@unittest.skipUnless(os.getenv("UAV_TEST_ISOLATED") == "1", "Use the isolated test runner")
class AuthenticationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for name, role in (("auth-test-admin", "admin"), ("auth-test-operator", "operator"), ("auth-test-viewer", "viewer")):
            ensure_user(name, role)
        cls.original_hash = hash_password(TEST_PASSWORD)
        cls.evidence_root = Path(os.environ["UAV_TEST_RUN_DIR"]) / "auth-artifacts"
        cls.root_patch = patch.object(evidence_service, "project_root", cls.evidence_root)
        cls.dir_patch = patch.object(evidence_service, "evidence_dir", cls.evidence_root / "data/evidence")
        cls.root_patch.start()
        cls.dir_patch.start()

    @classmethod
    def tearDownClass(cls):
        cls.dir_patch.stop()
        cls.root_patch.stop()

    def setUp(self):
        with get_pg_connection() as conn:
            conn.execute("TRUNCATE auth_sessions, auth_login_attempts")
            conn.execute("TRUNCATE detections, sessions RESTART IDENTITY")
            conn.execute("UPDATE app_users SET is_active = TRUE, password_hash = %s WHERE username LIKE 'auth-test-%%'", (self.original_hash,))
        video_service._monitors.clear()
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def login(self, name="auth-test-operator"):
        return sign_in(self.client, name)

    def test_anonymous_access_denied_for_every_business_surface(self):
        for path in ("/sessions", "/api/history", "/api/evidence/1/image", "/api/detection/health",
                     "/videos/info", "/videos/frame", "/videos/sessions/missing/monitor", "/health/ready",
                     "/openapi.json", "/docs", "/auth/me"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)
        response = self.client.get("/web/", follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/login")
        self.assertEqual(self.client.get("/health").status_code, 200)
        for path in ("/login", "/web/login.js", "/web/login.css"):
            self.assertEqual(self.client.get(path).status_code, 200)

    def test_cookie_login_csrf_and_security_headers(self):
        response = self.login()
        cookie = response.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=strict", cookie)
        self.assertIn("Path=/", cookie)
        self.assertNotIn(TEST_PASSWORD, response.text)
        me = self.client.get("/auth/me")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["user"]["role"], "operator")
        self.assertEqual(me.json()["csrf_token"], response.json()["csrf_token"])
        self.assertEqual(me.headers["x-content-type-options"], "nosniff")
        self.assertEqual(me.headers["x-frame-options"], "DENY")
        self.assertIn("no-store", me.headers["cache-control"])
        self.assertIn("frame-ancestors 'none'", me.headers["content-security-policy"])

    def test_csrf_and_origin_required_for_mutations(self):
        self.login()
        for csrf in (None, "wrong", "é"):
            headers = {"X-CSRF-Token": csrf} if csrf is not None else {}
            self.client.headers.pop("X-CSRF-Token", None)
            # HTTP header encoding is latin-1, including the malformed non-ASCII case.
            response = self.client.post("/sessions", json={"source": "data/videos/test.mp4"},
                                        headers=headers if csrf != "é" else {"X-CSRF-Token": b"\xe9"})
            self.assertEqual(response.status_code, 403)
        csrf = self.client.get("/auth/me").json()["csrf_token"]
        response = self.client.post("/sessions", json={"source": "data/videos/test.mp4"},
                                    headers={"X-CSRF-Token": csrf, "Origin": "https://attacker.invalid"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.post("/auth/logout").status_code, 403)

    def test_login_rejects_cross_origin_missing_origin_and_non_json(self):
        fields = {"username": "auth-test-operator", "password": TEST_PASSWORD}
        self.assertEqual(self.client.post("/auth/login", json=fields).status_code, 403)
        self.assertEqual(self.client.post("/auth/login", json=fields, headers={"Origin":"https://attacker.invalid"}).status_code, 403)
        self.assertEqual(self.client.post("/auth/login", content="username=x", headers={"Origin":"http://testserver", "Content-Type":"application/x-www-form-urlencoded"}).status_code, 415)

    def test_invalid_credentials_do_not_reveal_account_or_password(self):
        self.client.headers["Origin"] = "http://testserver"
        responses = [self.client.post("/auth/login", json={"username": user, "password": "wrong-password"})
                     for user in ("auth-test-operator", "does-not-exist")]
        self.assertEqual([r.status_code for r in responses], [401, 401])
        self.assertEqual(responses[0].json()["detail"], responses[1].json()["detail"])
        bad = self.client.post("/auth/login", json={"username":"auth-test-operator", "password": "secret-marker", "extra":True})
        self.assertEqual(bad.status_code, 400)
        self.assertNotIn("secret-marker", bad.text)

    def test_logout_revokes_replayed_cookie(self):
        self.login()
        raw = self.client.cookies.get(security_settings().cookie_name)
        self.assertEqual(self.client.post("/auth/logout").status_code, 200)
        self.assertEqual(self.client.get("/api/history").status_code, 401)
        replay = self.client.get("/api/history", headers={"Cookie":f"{security_settings().cookie_name}={raw}"})
        self.assertEqual(replay.status_code, 401)

    def test_tokens_are_not_accepted_in_query_or_authorization_header(self):
        self.login()
        raw = self.client.cookies.get(security_settings().cookie_name)
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/history?token="+raw).status_code, 401)
        self.assertEqual(self.client.get("/api/history", headers={"Authorization":"Bearer "+raw}).status_code, 401)

    def test_login_session_token_is_hashed_in_database(self):
        self.login()
        raw = self.client.cookies.get(security_settings().cookie_name)
        with get_pg_connection() as conn:
            row = conn.execute("SELECT token_hash FROM auth_sessions WHERE token_hash = %s", (token_hash(raw),)).fetchone()
        self.assertIsNotNone(row)
        self.assertNotEqual(row["token_hash"], raw)

    def test_expired_and_idle_sessions_are_rejected(self):
        for column, interval in (("expires_at", "1 second"), ("last_seen", "31 minutes")):
            self.login()
            with get_pg_connection() as conn:
                conn.execute(f"UPDATE auth_sessions SET {column} = CURRENT_TIMESTAMP - INTERVAL '{interval}'")
            self.assertEqual(self.client.get("/auth/me").status_code, 401)

    def test_viewer_cannot_control_sources_or_write_history(self):
        self.login("auth-test-viewer")
        for path in ("/sessions", "/api/history", "/health/ready"):
            self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.post("/sessions", json={"source":"data/videos/test.mp4"}).status_code, 403)
        self.assertEqual(self.client.patch("/api/alerts/1/status", json={"alert_status":"CONFIRMED"}).status_code, 403)
        self.assertEqual(self.client.get("/videos/frame").status_code, 403)
        self.assertEqual(self.client.post("/auth/logout").status_code, 200)

    def test_password_change_revokes_all_existing_sessions(self):
        self.login()
        other = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(other.close)
        sign_in(other, "auth-test-operator")
        response = self.client.post("/auth/password", json={"current_password":TEST_PASSWORD, "new_password":"Updated-test-passphrase-2026!"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)
        self.assertEqual(other.get("/auth/me").status_code, 401)
        response = self.client.post("/auth/login", json={"username":"auth-test-operator", "password":"Updated-test-passphrase-2026!"})
        self.assertEqual(response.status_code, 200)

    def test_password_change_checks_current_password_and_length(self):
        self.login()
        for current, new in (("wrong", "Updated-test-passphrase-2026!"), (TEST_PASSWORD, "short")):
            response = self.client.post("/auth/password", json={"current_password":current, "new_password":new})
            self.assertEqual(response.status_code, 400)

    def test_disable_account_revokes_sessions(self):
        self.login()
        auth_service.set_active("auth-test-operator", False)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)

    def test_last_administrator_cannot_be_disabled(self):
        with get_pg_connection() as conn:
            conn.execute("UPDATE app_users SET is_active = FALSE WHERE role = 'admin' AND username != 'auth-test-admin'")
        with self.assertRaisesRegex(ValueError, "last active"):
            auth_service.set_active("auth-test-admin", False)

    def test_password_reset_revokes_old_cookie_and_clears_account_lock(self):
        self.login()
        auth_service.set_password("auth-test-operator", "Reset-test-passphrase-2026!")
        self.assertEqual(self.client.get("/auth/me").status_code, 401)
        response = self.client.post("/auth/login", json={"username":"auth-test-operator", "password":"Reset-test-passphrase-2026!"})
        self.assertEqual(response.status_code, 200)

    def test_persistent_account_login_rate_limit(self):
        for _ in range(5):
            with self.assertRaises(AuthError) as rejected:
                AuthService().login("auth-test-operator", "wrong-password", "192.0.2.1")
            self.assertEqual(rejected.exception.status_code, 401)
        with self.assertRaises(AuthError) as blocked:
            AuthService().login("auth-test-operator", TEST_PASSWORD, "192.0.2.2")
        self.assertEqual(blocked.exception.status_code, 429)
        with get_pg_connection() as conn:
            conn.execute("UPDATE auth_login_attempts SET window_start = CURRENT_TIMESTAMP - INTERVAL '16 minutes'")
        token, _ = AuthService().login("auth-test-operator", TEST_PASSWORD, "192.0.2.2")
        self.assertTrue(token)

    def test_invalid_host_and_spoofed_forwarded_host(self):
        self.assertEqual(self.client.get("/health", headers={"Host":"attacker.invalid"}).status_code, 400)
        self.assertEqual(self.client.get("/health", headers={"Host":"testserver/path"}).status_code, 400)
        self.assertEqual(self.client.get("/health", headers={"X-Forwarded-Host":"attacker.invalid"}).status_code, 200)

    def test_authentication_database_failure_returns_503(self):
        self.login()
        with patch("backend.services.auth_service.get_pg_connection", side_effect=psycopg.OperationalError("private-database-detail")):
            response = self.client.get("/api/history")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private-database-detail", response.text)

    def test_production_requires_https_secure_cookie_and_explicit_hosts(self):
        cases = [
            {"UAV_PUBLIC_ORIGIN":"http://example.test", "UAV_COOKIE_SECURE":"true", "UAV_ALLOWED_HOSTS":"example.test"},
            {"UAV_PUBLIC_ORIGIN":"https://example.test", "UAV_COOKIE_SECURE":"false", "UAV_ALLOWED_HOSTS":"example.test"},
            {"UAV_PUBLIC_ORIGIN":"https://example.test", "UAV_COOKIE_SECURE":"true", "UAV_ALLOWED_HOSTS":"*"},
        ]
        for values in cases:
            with patch.dict(os.environ, {"UAV_ENV":"production", **values}):
                security_settings.cache_clear()
                with self.assertRaises(ValueError):security_settings()
        security_settings.cache_clear()

    def test_production_cookie_and_hsts(self):
        with patch.dict(os.environ, {"UAV_ENV":"production", "UAV_PUBLIC_ORIGIN":"https://uavcnpm.ductruc.site",
                                   "UAV_ALLOWED_HOSTS":"uavcnpm.ductruc.site", "UAV_COOKIE_SECURE":"true"}):
            security_settings.cache_clear()
            try:
                with TestClient(app, base_url="https://uavcnpm.ductruc.site", raise_server_exceptions=False) as client:
                    response = sign_in(client, "auth-test-operator")
                    self.assertIn("__Host-uav_session=", response.headers["set-cookie"])
                    self.assertIn("Secure", response.headers["set-cookie"])
                    self.assertIn("HttpOnly", response.headers["set-cookie"])
                    self.assertIn("max-age=", response.headers["strict-transport-security"])
                    self.assertEqual(client.get("/auth/me").status_code, 200)
            finally:
                security_settings.cache_clear()

    def test_scrypt_hashes_use_unique_salts_and_verify(self):
        first, second = hash_password(TEST_PASSWORD), hash_password(TEST_PASSWORD)
        self.assertNotEqual(first, second)
        self.assertNotIn(TEST_PASSWORD, first)
        self.assertTrue(verify_password(TEST_PASSWORD, first))
        self.assertFalse(verify_password("wrong", first))
        self.assertFalse(verify_password(TEST_PASSWORD, "malformed"))
        with self.assertRaises(ValueError):normalize_username("../admin")

    def test_monitor_stream_ends_when_login_is_revoked(self):
        self.login()
        session = self.client.post("/sessions", json={"source":"data/videos/test.mp4"}).json()["session_id"]
        self.assertEqual(self.client.post(f"/sessions/{session}/start").status_code, 200)
        raw = self.client.cookies.get(security_settings().cookie_name)
        cap = FakeCapture()
        with patch.object(video_service,"open_capture",return_value=cap), patch(
                "backend.services.video_service_pg.detect_frame",return_value=[DETECTION]):
            stream = video_service.generate_monitoring_stream(session, transport="sse",
                authorize=lambda: bool(auth_service.authenticate_hash(token_hash(raw))))
            self.assertTrue(next(stream).startswith(b"event: frame\ndata: "))
            auth_service.logout(token_hash(raw))
            with patch("backend.services.video_service_pg.time.monotonic",return_value=float("inf")):
                self.assertEqual(list(stream), [])
        self.assertTrue(cap.released)
        self.assertNotIn(session, video_service._monitors)

    def test_monitor_capacity_is_bounded(self):
        self.login()
        ids=[self.client.post("/sessions",json={"source":"data/videos/test.mp4"}).json()["session_id"] for _ in range(3)]
        tokens=[video_service.reserve_monitor(sid) for sid in ids[:2]]
        with self.assertRaises(ValueError):video_service.reserve_monitor(ids[2])
        for sid, token in zip(ids,tokens):video_service.release_monitor(sid,token)

    def test_login_rotates_and_revokes_previous_session(self):
        self.login()
        previous=self.client.cookies.get(security_settings().cookie_name)
        self.login()
        current=self.client.cookies.get(security_settings().cookie_name)
        self.assertNotEqual(previous,current)
        replay=self.client.get("/auth/me",headers={"Cookie":security_settings().cookie_name+"="+previous})
        self.assertEqual(replay.status_code,401)
        self.assertEqual(self.client.get("/auth/me").status_code,200)

    def test_forwarded_ip_is_accepted_only_from_explicit_proxy(self):
        headers=[(b"x-uav-client-ip",b"198.51.100.10"),(b"x-forwarded-for",b"198.51.100.20")]
        def request(peer, request_headers):
            return Request({"type":"http","method":"GET","path":"/","headers":request_headers,
                            "client":(peer,1234),"server":("testserver",80),"scheme":"http","query_string":b""})
        self.assertEqual(client_ip(request("203.0.113.1",headers)),"203.0.113.1")
        self.assertEqual(client_ip(request("127.0.0.1",headers)),"198.51.100.10")
        self.assertEqual(client_ip(request("127.0.0.1",[(b"x-forwarded-for",b"198.51.100.20")])),"127.0.0.1")

    def test_authentication_body_size_is_bounded(self):
        response=self.client.post("/auth/login",content=b"x"*2049,
                                  headers={"Origin":"http://testserver","Content-Type":"application/json"})
        self.assertEqual(response.status_code,413)

    def test_ip_rate_limit_is_persistent(self):
        with get_pg_connection() as conn:
            conn.execute("INSERT INTO auth_login_attempts (attempt_key, attempts) VALUES (%s, 60)",
                         (token_hash("ip:192.0.2.42"),))
        with self.assertRaises(AuthError) as blocked:
            AuthService().login("auth-test-operator",TEST_PASSWORD,"192.0.2.42")
        self.assertEqual(blocked.exception.status_code,429)

    def test_cross_site_monitoring_request_is_rejected(self):
        self.login()
        response=self.client.get("/videos/sessions/missing/monitor?transport=sse",headers={"Sec-Fetch-Site":"same-site"})
        self.assertEqual(response.status_code,403)
