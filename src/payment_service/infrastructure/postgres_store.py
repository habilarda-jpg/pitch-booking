from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from payment_service.application.ports import PaymentStore
from payment_service.domain.payment import Payment, PaymentStatus

COLUMNS = "payment_id, idempotency_key, request_fingerprint, amount_kurus, reference, card_last4, status"


def payment_from(row: dict[str, Any]) -> Payment:
    return Payment(
        payment_id=row["payment_id"],
        idempotency_key=row["idempotency_key"],
        request_fingerprint=row["request_fingerprint"],
        amount_kurus=row["amount_kurus"],
        reference=row["reference"],
        card_last4=row["card_last4"],
        status=PaymentStatus(row["status"]),
    )


class PostgresPaymentStore(PaymentStore):
    def __init__(self, url: str, min_size: int = 1, max_size: int = 2) -> None:
        self._pool: ConnectionPool[Connection[dict[str, Any]]] = ConnectionPool(
            url,
            min_size=min_size,
            max_size=max_size,
            kwargs={"prepare_threshold": None, "row_factory": dict_row},
            check=ConnectionPool.check_connection,
            max_idle=300,
            timeout=10,
            name="payment",
            open=True,
        )

    def next_id(self) -> str:
        with self._pool.connection() as conn:
            row = conn.execute("select nextval('payment.payment_number_seq') as n").fetchone()
        assert row is not None
        return f"PAY-{row['n']}"

    def save(self, payment: Payment) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                f"insert into payment.payments ({COLUMNS}) values (%s, %s, %s, %s, %s, %s, %s)",
                (
                    payment.payment_id,
                    payment.idempotency_key,
                    payment.request_fingerprint,
                    payment.amount_kurus,
                    payment.reference,
                    payment.card_last4,
                    payment.status.value,
                ),
            )

    def get(self, payment_id: str) -> Payment | None:
        return self._find("payment_id", payment_id)

    def find_by_idempotency_key(self, key: str) -> Payment | None:
        return self._find("idempotency_key", key)

    def all(self) -> list[Payment]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                f"select {COLUMNS} from payment.payments order by created_at, payment_id"
            ).fetchall()
        return [payment_from(row) for row in rows]

    def close(self) -> None:
        self._pool.close()

    def _find(self, column: str, value: str) -> Payment | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                f"select {COLUMNS} from payment.payments where {column} = %s", (value,)
            ).fetchone()
        return payment_from(row) if row else None
