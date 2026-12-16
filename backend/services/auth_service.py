"""Persistent, revocable sessions and login throttling; no default account."""
import logging
import secrets
import threading

from backend.database.postgres_connection import get_pg_connection
from backend.security import (dummy_password_check, hash_password, normalize_username,
                              security_settings, token_hash, valid_token, verify_password)

logger = logging.getLogger("uav.auth")
_password_slots = threading.BoundedSemaphore(2)


class AuthError(ValueError):
    def __init__(self, status_code, detail):
        self.status_code, self.detail = status_code, detail
        super().__init__(detail)


class AuthService:
    def create_user(self, username, password, role="operator"):
        username = normalize_username(username)
        if role not in {"admin", "operator", "viewer"}:
            raise ValueError("Invalid role")
        password_hash = hash_password(password)
        with get_pg_connection() as conn:
            row = conn.execute(
                "INSERT INTO app_users (username, password_hash, role) VALUES (%s, %s, %s) RETURNING user_id, username, role",
                (username, password_hash, role),
            ).fetchone()
        logger.info("User created id=%s role=%s", row["user_id"], role)
        return row

    def _consume_attempt(self, conn, key, limit):
        row = conn.execute(
            """INSERT INTO auth_login_attempts (attempt_key, attempts) VALUES (%s, 1)
               ON CONFLICT (attempt_key) DO UPDATE SET
                 attempts = CASE WHEN auth_login_attempts.window_start < CURRENT_TIMESTAMP - INTERVAL '15 minutes'
                                 THEN 1 ELSE LEAST(auth_login_attempts.attempts + 1, 1000000000) END,
                 window_start = CASE WHEN auth_login_attempts.window_start < CURRENT_TIMESTAMP - INTERVAL '15 minutes'
                                     THEN CURRENT_TIMESTAMP ELSE auth_login_attempts.window_start END
               RETURNING attempts""", (token_hash(key),),
        ).fetchone()
        return row["attempts"] <= limit

    def _allow_login(self, username, address):
        with get_pg_connection() as conn:
            conn.execute("DELETE FROM auth_login_attempts WHERE window_start < CURRENT_TIMESTAMP - INTERVAL '1 day'")
            allowed = self._consume_attempt(conn, "ip:" + address, 60)
            if allowed:
                allowed = self._consume_attempt(conn, "user:" + username, 5)
        return allowed

    def login(self, username, password, address, previous_token=None):
        try:
            username = normalize_username(username)
            valid_username = True
        except ValueError:
            username = "invalid-username"
            valid_username = False
        if not self._allow_login(username, address):
            raise AuthError(429, "Too many login attempts. Try again in 15 minutes.")
        if not _password_slots.acquire(blocking=False):
            raise AuthError(429, "Login service busy. Try again shortly.")
        try:
            with get_pg_connection() as conn:
                user = conn.execute("SELECT * FROM app_users WHERE username = %s", (username,)).fetchone()
            if user is None or not valid_username:
                dummy_password_check(password)
                correct = False
            else:
                correct = verify_password(password, user["password_hash"]) and user["is_active"]
            if not correct:
                logger.warning("Login rejected")
                raise AuthError(401, "Invalid username or password")
            raw = secrets.token_urlsafe(32)
            with get_pg_connection() as conn:
                # Serialize issuance with password resets/account disabling. Without this
                # lock, a session inserted concurrently could escape reset revocation.
                current = conn.execute(
                    "SELECT user_id FROM app_users WHERE user_id = %s AND password_hash = %s AND is_active FOR UPDATE",
                    (user["user_id"], user["password_hash"]),
                ).fetchone()
                if current is None:
                    raise AuthError(401, "Invalid username or password")
                row = conn.execute(
                    """INSERT INTO auth_sessions (token_hash, user_id, expires_at)
                       SELECT %s, user_id, CURRENT_TIMESTAMP + (%s * INTERVAL '1 hour')
                       FROM app_users WHERE user_id = %s AND password_hash = %s AND is_active
                       RETURNING expires_at""",
                    (token_hash(raw), security_settings().session_hours, user["user_id"], user["password_hash"]),
                ).fetchone()
                if row is None:
                    raise AuthError(401, "Invalid username or password")
                conn.execute("DELETE FROM auth_login_attempts WHERE attempt_key = %s", (token_hash("user:" + username),))
                if valid_token(previous_token):
                    conn.execute("UPDATE auth_sessions SET revoked_at = CURRENT_TIMESTAMP WHERE token_hash = %s", (token_hash(previous_token),))
                conn.execute("DELETE FROM auth_sessions WHERE expires_at < CURRENT_TIMESTAMP - INTERVAL '1 day'")
                # Keep at most five live login sessions for one account.
                conn.execute(
                    """UPDATE auth_sessions SET revoked_at = CURRENT_TIMESTAMP WHERE token_hash IN (
                       SELECT token_hash FROM auth_sessions WHERE user_id = %s AND revoked_at IS NULL
                       ORDER BY created_at DESC, token_hash DESC OFFSET 5)""", (user["user_id"],),
                )
            logger.info("Login accepted user_id=%s", user["user_id"])
            return raw, {"user_id": user["user_id"], "username": user["username"], "role": user["role"], "expires_at": row["expires_at"]}
        finally:
            _password_slots.release()

    def authenticate_hash(self, hashed, touch=True):
        with get_pg_connection() as conn:
            row = conn.execute(
                """SELECT u.user_id, u.username, u.role, s.expires_at, s.token_hash
                   FROM auth_sessions s JOIN app_users u ON u.user_id = s.user_id
                   WHERE s.token_hash = %s AND u.is_active AND s.revoked_at IS NULL
                     AND s.expires_at > CURRENT_TIMESTAMP
                     AND s.last_seen > CURRENT_TIMESTAMP - (%s * INTERVAL '1 minute')""",
                (hashed, security_settings().idle_minutes),
            ).fetchone()
            if row and touch:
                conn.execute(
                    """UPDATE auth_sessions SET last_seen = CURRENT_TIMESTAMP
                       WHERE token_hash = %s AND last_seen < CURRENT_TIMESTAMP - INTERVAL '30 seconds'""", (hashed,),
                )
        return row

    def authenticate(self, raw):
        return self.authenticate_hash(token_hash(raw)) if valid_token(raw) else None

    def logout(self, hashed):
        with get_pg_connection() as conn:
            conn.execute("UPDATE auth_sessions SET revoked_at = CURRENT_TIMESTAMP WHERE token_hash = %s", (hashed,))

    def change_password(self, user_id, current_password, new_password):
        if not _password_slots.acquire(blocking=False):
            raise AuthError(429, "Password service busy. Try again shortly.")
        try:
            if not self._allow_login("password-change-" + str(user_id), "password-change-" + str(user_id)):
                raise AuthError(429, "Too many password change attempts. Try again later.")
            return self._change_password(user_id, current_password, new_password)
        finally:
            _password_slots.release()

    def _change_password(self, user_id, current_password, new_password):
        with get_pg_connection() as conn:
            user = conn.execute("SELECT password_hash FROM app_users WHERE user_id = %s AND is_active", (user_id,)).fetchone()
        if not user or not verify_password(current_password, user["password_hash"]):
            raise AuthError(400, "Current password is incorrect")
        encoded = hash_password(new_password)
        with get_pg_connection() as conn:
            changed = conn.execute(
                "UPDATE app_users SET password_hash = %s WHERE user_id = %s AND password_hash = %s RETURNING user_id",
                (encoded, user_id, user["password_hash"]),
            ).fetchone()
            if changed is None:
                raise AuthError(409, "Account changed. Please sign in again.")
            conn.execute("UPDATE auth_sessions SET revoked_at = CURRENT_TIMESTAMP WHERE user_id = %s", (user_id,))
        logger.info("Password changed, sessions revoked user_id=%s", user_id)

    def set_password(self, username, password):
        encoded = hash_password(password)
        with get_pg_connection() as conn:
            row = conn.execute("UPDATE app_users SET password_hash = %s WHERE username = %s RETURNING user_id",
                               (encoded, normalize_username(username))).fetchone()
            if row is None:
                raise ValueError("User not found")
            conn.execute("UPDATE auth_sessions SET revoked_at = CURRENT_TIMESTAMP WHERE user_id = %s", (row["user_id"],))
            conn.execute("DELETE FROM auth_login_attempts WHERE attempt_key = %s", (token_hash("user:" + normalize_username(username)),))

    def set_active(self, username, active):
        with get_pg_connection() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(742031)")
            user = conn.execute("SELECT user_id, role, is_active FROM app_users WHERE username = %s FOR UPDATE",
                                (normalize_username(username),)).fetchone()
            if user is None:
                raise ValueError("User not found")
            if not active and user["role"] == "admin" and user["is_active"]:
                count = conn.execute("SELECT COUNT(*) AS n FROM app_users WHERE role = 'admin' AND is_active").fetchone()["n"]
                if count <= 1:
                    raise ValueError("Cannot disable the last active administrator")
            conn.execute("UPDATE app_users SET is_active = %s WHERE user_id = %s", (active, user["user_id"]))
            if not active:
                conn.execute("UPDATE auth_sessions SET revoked_at = CURRENT_TIMESTAMP WHERE user_id = %s", (user["user_id"],))

    def list_users(self):
        with get_pg_connection() as conn:
            return conn.execute("SELECT user_id, username, role, is_active FROM app_users ORDER BY user_id").fetchall()


auth_service = AuthService()
