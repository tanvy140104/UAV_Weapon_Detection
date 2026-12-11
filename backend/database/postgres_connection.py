"""Transactional PostgreSQL connections shared by backend services."""
import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from backend.config import database_options


class DatabaseNotConfigured(RuntimeError):
    pass


def get_pg_connection(password=None):
    parameters = database_options(password)
    if not parameters["password"]:
        raise DatabaseNotConfigured("Chua cau hinh UAV_PG_PASSWORD")
    for name, value in parameters.items():
        if isinstance(value, str) and "\x00" in value:
            raise DatabaseNotConfigured(f"Tham so {name} chua ky tu khong hop le")
    # Let libpq's supported builder escape each value, and pass the validated
    # string explicitly instead of starting Connection.connect with empty conninfo.
    conninfo = make_conninfo(**parameters)
    return psycopg.connect(conninfo, row_factory=dict_row)
