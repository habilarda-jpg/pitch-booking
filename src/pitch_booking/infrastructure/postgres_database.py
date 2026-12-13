from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

Row = dict[str, Any]

_current_connection: ContextVar[Connection[Row] | None] = ContextVar(
    "booking_connection", default=None
)


class PostgresDatabase:
    def __init__(self, url: str, min_size: int = 1, max_size: int = 3) -> None:
        self._pool: ConnectionPool[Connection[Row]] = ConnectionPool(
            url,
            min_size=min_size,
            max_size=max_size,
            kwargs={"prepare_threshold": None, "row_factory": dict_row},
            check=ConnectionPool.check_connection,
            max_idle=300,
            timeout=10,
            name="booking",
            open=True,
        )

    @contextmanager
    def connection(self) -> Iterator[Connection[Row]]:
        current = _current_connection.get()
        if current is not None:
            yield current
            return
        with self._pool.connection() as conn:
            yield conn

    @contextmanager
    def transaction(self) -> Iterator[Connection[Row]]:
        if _current_connection.get() is not None:
            with self.connection() as conn:
                yield conn
            return
        with self._pool.connection() as conn:
            token = _current_connection.set(conn)
            try:
                yield conn
            finally:
                _current_connection.reset(token)

    def close(self) -> None:
        self._pool.close()
