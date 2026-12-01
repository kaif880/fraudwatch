from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA = Path(__file__).with_name("schema.sql").read_text()


def make_pool(url: str) -> ConnectionPool:
    pool = ConnectionPool(url, min_size=1, max_size=10, kwargs={"row_factory": dict_row}, open=False)
    pool.open(wait=True, timeout=30)
    return pool


def init_schema(pool: ConnectionPool) -> None:
    # The advisory lock stops two starting processes from creating tables at once.
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(727001)")
        conn.execute(SCHEMA)
