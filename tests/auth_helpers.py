"""Fixtures only for the isolated runner database; never bootstrap a real account."""
import os

from backend.database.postgres_connection import get_pg_connection
from backend.services.auth_service import auth_service

TEST_PASSWORD = "Isolated-web-test-passphrase-2026!"


def ensure_user(username, role):
    if os.getenv("UAV_TEST_ISOLATED") != "1" or os.getenv("UAV_PG_DATABASE") != "uav_backend_test":
        raise RuntimeError("Account fixtures require the isolated test database")
    with get_pg_connection() as conn:
        found = conn.execute("SELECT user_id FROM app_users WHERE username = %s", (username,)).fetchone()
    if not found:
        auth_service.create_user(username, TEST_PASSWORD, role)


def sign_in(client, username="backend-test-operator"):
    client.headers["Origin"] = str(client.base_url).rstrip("/")
    response = client.post("/auth/login", json={"username": username, "password": TEST_PASSWORD})
    if response.status_code != 200:
        raise AssertionError(response.text)
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    return response
