import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import count
from threading import Lock

from payment_service.application.ports import CardRepository, WalletLedger
from payment_service.domain.card import Card
from payment_service.domain.user import UserId
from payment_service.domain.wallet import LedgerEntry, Wallet


class InMemoryCardRepository(CardRepository):
    def __init__(self) -> None:
        self._cards: dict[str, Card] = {}

    def next_id(self) -> str:
        return f"card_{uuid.uuid4().hex[:16]}"

    def add(self, card: Card) -> None:
        self._cards[card.card_id] = card

    def get(self, card_id: str) -> Card | None:
        return self._cards.get(card_id)

    def list_for_user(self, user_id: UserId) -> list[Card]:
        return [c for c in self._cards.values() if c.user_id == user_id]

    def delete(self, card_id: str) -> None:
        self._cards.pop(card_id, None)

    def all(self) -> list[Card]:
        return list(self._cards.values())


class InMemoryWalletLedger(WalletLedger):
    def __init__(self) -> None:
        self._entries: list[LedgerEntry] = []
        self._ids = count(1000)
        self._guard = Lock()
        self._locks: dict[str, Lock] = {}

    def next_entry_id(self) -> str:
        return f"TXN-{next(self._ids)}"

    @contextmanager
    def locked_wallet(self, user_id: UserId) -> Iterator[Wallet]:
        with self._guard:
            lock = self._locks.setdefault(user_id, Lock())
        with lock:
            yield self.snapshot(user_id)

    def snapshot(self, user_id: UserId) -> Wallet:
        return Wallet.from_entries(user_id, self._of(user_id))

    def append(self, wallet: Wallet, entry: LedgerEntry) -> None:
        self._entries.append(entry)

    def find_by_idempotency_key(self, user_id: UserId, key: str) -> LedgerEntry | None:
        return next((e for e in self._of(user_id) if e.idempotency_key == key), None)

    def entries_for(self, user_id: UserId, limit: int) -> list[LedgerEntry]:
        return list(reversed(self._of(user_id)))[:limit]

    def entries_with_reference(self, user_id: UserId, reference: str) -> list[LedgerEntry]:
        return [e for e in self._of(user_id) if e.reference == reference]

    def get(self, entry_id: str) -> LedgerEntry | None:
        return next((e for e in self._entries if e.entry_id == entry_id), None)

    def all(self) -> list[LedgerEntry]:
        return list(self._entries)

    def _of(self, user_id: UserId) -> list[LedgerEntry]:
        return [e for e in self._entries if e.user_id == user_id]
