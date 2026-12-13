from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime

from payment_service.domain.card import Card
from payment_service.domain.user import UserId
from payment_service.domain.wallet import LedgerEntry, Wallet


class CardRepository(ABC):
    @abstractmethod
    def next_id(self) -> str: ...

    @abstractmethod
    def add(self, card: Card) -> None: ...

    @abstractmethod
    def get(self, card_id: str) -> Card | None: ...

    @abstractmethod
    def list_for_user(self, user_id: UserId) -> list[Card]: ...

    @abstractmethod
    def delete(self, card_id: str) -> None: ...


class WalletLedger(ABC):
    @abstractmethod
    def next_entry_id(self) -> str: ...

    @abstractmethod
    def locked_wallet(self, user_id: UserId) -> AbstractContextManager[Wallet]: ...

    @abstractmethod
    def snapshot(self, user_id: UserId) -> Wallet: ...

    @abstractmethod
    def append(self, wallet: Wallet, entry: LedgerEntry) -> None: ...

    @abstractmethod
    def find_by_idempotency_key(self, user_id: UserId, key: str) -> LedgerEntry | None: ...

    @abstractmethod
    def entries_for(self, user_id: UserId, limit: int) -> list[LedgerEntry]: ...

    @abstractmethod
    def entries_with_reference(self, user_id: UserId, reference: str) -> list[LedgerEntry]: ...

    @abstractmethod
    def get(self, entry_id: str) -> LedgerEntry | None: ...


class Clock(ABC):
    @abstractmethod
    def now(self) -> datetime: ...


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: UserId
    email: str


class AuthenticationError(Exception):
    pass


class TokenVerifier(ABC):
    @abstractmethod
    def verify(self, token: str) -> AuthenticatedUser: ...
