import os
from contextlib import contextmanager
from typing import Iterator

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://reelearn:reelearn_local_password@db:5432/reelearn",
)


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    """Open a PostgreSQL connection with pgvector and dict rows enabled."""
    conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    register_vector(conn)
    try:
        yield conn
    finally:
        conn.close()
