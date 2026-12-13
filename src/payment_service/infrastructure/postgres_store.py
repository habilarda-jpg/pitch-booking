import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from psycopg import Connection, errors
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from payment_service.application.ports import CardRepository, WalletLedger
from payment_service.domain.card import Card
from payment_service.domain.errors import InsufficientBalanceError
from payment_service.domain.user import UserId
from payment_service.domain.wallet import EntryType, LedgerEntry, Wallet

Row = dict[str, Any]

CARD_COLUMNS = "card_id, user_id, token, brand, last4, expiry_month, expiry_year"
ENTRY_COLUMNS = (
    "entry_id, user_id, type, amount_kurus, reference, idempotency_key, "
    "request_fingerprint, created_at, card_id"
)

_current_connection: ContextVar[Connection[Row] | None] = ContextVar(
    "payment_connection", default=None
)


class PaymentDatabase:
    def __init__(self, url: str, min_size: int = 1, max_size: int = 2) -> None:
        self._pool: ConnectionPool[Connection[Row]] = ConnectionPool(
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


def card_from(row: Row) -> Card:
    return Card(
        card_id=row["card_id"],
        user_id=UserId(str(row["user_id"])),
        token=row["token"],
        brand=row["brand"],
        last4=row["last4"],
        expiry_month=row["expiry_month"],
        expiry_year=row["expiry_year"],
    )


def entry_from(row: Row) -> LedgerEntry:
    return LedgerEntry(
        entry_id=row["entry_id"],
        user_id=UserId(str(row["user_id"])),
        type=EntryType(row["type"]),
        amount_kurus=row["amount_kurus"],
        reference=row["reference"],
        idempotency_key=row["idempotency_key"],
        request_fingerprint=row["request_fingerprint"],
        created_at=row["created_at"],
        card_id=row["card_id"],
    )


class PostgresCardRepository(CardRepository):
    def __init__(self, db: PaymentDatabase) -> None:
        self._db = db

    def next_id(self) -> str:
        return f"card_{uuid.uuid4().hex[:16]}"

    def add(self, card: Card) -> None:
        with self._db.connection() as conn:
            conn.execute(
                f"insert into payment.cards ({CARD_COLUMNS}) values (%s, %s, %s, %s, %s, %s, %s)",
                (
                    card.card_id,
                    card.user_id,
                    card.token,
                    card.brand,
                    card.last4,
                    card.expiry_month,
                    card.expiry_year,
                ),
            )

    def get(self, card_id: str) -> Card | None:
        with self._db.connection() as conn:
            row = conn.execute(
                f"select {CARD_COLUMNS} from payment.cards where card_id = %s", (card_id,)
            ).fetchone()
        return card_from(row) if row else None

    def list_for_user(self, user_id: UserId) -> list[Card]:
        with self._db.connection() as conn:
            rows = conn.execute(
                f"select {CARD_COLUMNS} from payment.cards where user_id = %s order by created_at",
                (user_id,),
            ).fetchall()
        return [card_from(row) for row in rows]

    def delete(self, card_id: str) -> None:
        with self._db.connection() as conn:
            conn.execute("delete from payment.cards where card_id = %s", (card_id,))


class PostgresWalletLedger(WalletLedger):
    def __init__(self, db: PaymentDatabase) -> None:
        self._db = db

    def next_entry_id(self) -> str:
        with self._db.connection() as conn:
            row = conn.execute("select nextval('payment.ledger_entry_seq') as n").fetchone()
        assert row is not None
        return f"TXN-{row['n']}"

    @contextmanager
    def locked_wallet(self, user_id: UserId) -> Iterator[Wallet]:
        with self._db.transaction() as conn:
            conn.execute(
                "insert into payment.wallets (user_id) values (%s) on conflict (user_id) do nothing",
                (user_id,),
            )
            row = conn.execute(
                "select balance_kurus from payment.wallets where user_id = %s for update", (user_id,)
            ).fetchone()
            assert row is not None
            yield Wallet(user_id, row["balance_kurus"])

    def snapshot(self, user_id: UserId) -> Wallet:
        with self._db.connection() as conn:
            row = conn.execute(
                "select balance_kurus from payment.wallets where user_id = %s", (user_id,)
            ).fetchone()
        return Wallet(user_id, row["balance_kurus"] if row else 0)

    def append(self, wallet: Wallet, entry: LedgerEntry) -> None:
        try:
            with self._db.connection() as conn:
                conn.execute(
                    f"insert into payment.wallet_entries ({ENTRY_COLUMNS}) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        entry.entry_id,
                        entry.user_id,
                        entry.type.value,
                        entry.amount_kurus,
                        entry.reference,
                        entry.idempotency_key,
                        entry.request_fingerprint,
                        entry.created_at,
                        entry.card_id,
                    ),
                )
                conn.execute(
                    "update payment.wallets set balance_kurus = balance_kurus + %s, "
                    "updated_at = now() where user_id = %s",
                    (entry.signed_amount, entry.user_id),
                )
        except errors.CheckViolation as exc:
            raise InsufficientBalanceError(
                wallet.balance_kurus - entry.signed_amount, entry.amount_kurus
            ) from exc

    def find_by_idempotency_key(self, user_id: UserId, key: str) -> LedgerEntry | None:
        rows = self._select("user_id = %s and idempotency_key = %s", (user_id, key))
        return rows[0] if rows else None

    def entries_for(self, user_id: UserId, limit: int) -> list[LedgerEntry]:
        return self._select("user_id = %s", (user_id,), order="created_at desc, entry_id desc", limit=limit)

    def entries_with_reference(self, user_id: UserId, reference: str) -> list[LedgerEntry]:
        return self._select("user_id = %s and reference = %s", (user_id, reference))

    def get(self, entry_id: str) -> LedgerEntry | None:
        rows = self._select("entry_id = %s", (entry_id,))
        return rows[0] if rows else None

    def _select(
        self, condition: str, params: tuple[object, ...], order: str = "created_at, entry_id", limit: int | None = None
    ) -> list[LedgerEntry]:
        suffix = " limit %s" if limit is not None else ""
        values = params + ((limit,) if limit is not None else ())
        with self._db.connection() as conn:
            rows = conn.execute(
                f"select {ENTRY_COLUMNS} from payment.wallet_entries where {condition} "
                f"order by {order}{suffix}",
                values,
            ).fetchall()
        return [entry_from(row) for row in rows]
