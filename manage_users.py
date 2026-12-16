"""Local account administration. Passwords are read securely, never CLI arguments."""
import argparse
import getpass
import os

import psycopg

from backend.config import database_options
from backend.services.auth_service import auth_service


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["create-admin", "create", "set-password", "disable", "enable", "list"])
    parser.add_argument("--username")
    parser.add_argument("--role", choices=["operator", "viewer"], default="operator")
    args = parser.parse_args()
    if args.action != "list" and not args.username:
        parser.error("--username is required")
    if not database_options()["password"]:
        os.environ["UAV_PG_PASSWORD"] = getpass.getpass("Mat khau PostgreSQL: ")
    try:
        if args.action in {"create-admin", "create", "set-password"}:
            password = getpass.getpass("Mat khau Web moi (12-128 ky tu): ")
            if password != getpass.getpass("Nhap lai mat khau Web: "):
                raise ValueError("Passwords do not match")
            if args.action == "set-password":
                auth_service.set_password(args.username, password)
                print("Password updated; existing login sessions revoked.")
            else:
                role = "admin" if args.action == "create-admin" else args.role
                user = auth_service.create_user(args.username, password, role)
                print(f"Created {user['username']} ({role}). No default password is configured.")
        elif args.action in {"enable", "disable"}:
            auth_service.set_active(args.username, args.action == "enable")
            print("Account updated.")
        else:
            for user in auth_service.list_users():
                print(f"{user['user_id']} | {user['username']} | {user['role']} | active={user['is_active']}")
    except psycopg.errors.UniqueViolation:
        raise SystemExit("Username already exists. Use set-password to reset it.") from None
    except psycopg.Error as error:
        raise SystemExit(f"PostgreSQL unavailable or schema missing ({type(error).__name__}). Run backend.database.init_pg first.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
