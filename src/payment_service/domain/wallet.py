import hashlib
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from payment_service.domain.errors import (
    InsufficientBalanceError,
    InvalidAmountError,
    NothingToRefundError,
)
from payment_service.domain.user import UserId

MIN_TOP_UP_KURUS = 10_00
MAX_TOP_UP_KURUS = 20_000_00
MAX_BALANCE_KURUS = 100_000_00


class EntryType(StrEnum):
    TOP_UP = "TOP_UP"
    PAYMENT = "PAYMENT"
    REFUND = "REFUND"


SIGN = {EntryType.TOP_UP: 1, EntryType.PAYMENT: -1, EntryType.REFUND: 1}


def fingerprint(*parts: object) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()


@dataclass(frozen=True)
class LedgerEntry:
    entry_id: str
    user_id: UserId
    type: EntryType
    amount_kurus: int
    reference: str
    idempotency_key: str
    request_fingerprint: str
    created_at: datetime
    card_id: str | None = None

    @property
    def signed_amount(self) -> int:
        return SIGN[self.type] * self.amount_kurus


@dataclass(frozen=True)
class Request:
    entry_id: str
    reference: str
    idempotency_key: str
    request_fingerprint: str
    created_at: datetime


class Wallet:
    def __init__(self, user_id: UserId, balance_kurus: int = 0) -> None:
        self.user_id = user_id
        self.balance_kurus = balance_kurus

    @classmethod
    def from_entries(cls, user_id: UserId, entries: list[LedgerEntry]) -> "Wallet":
        return cls(user_id, sum(e.signed_amount for e in entries))

    def top_up(self, request: Request, amount_kurus: int, card_id: str) -> LedgerEntry:
        ensure_valid_top_up(amount_kurus)
        if self.balance_kurus + amount_kurus > MAX_BALANCE_KURUS:
            raise InvalidAmountError(f"A wallet can hold at most {MAX_BALANCE_KURUS} kuruş")
        return self._record(EntryType.TOP_UP, request, amount_kurus, card_id)

    def pay(self, request: Request, amount_kurus: int) -> LedgerEntry:
        ensure_positive(amount_kurus)
        if self.balance_kurus < amount_kurus:
            raise InsufficientBalanceError(self.balance_kurus, amount_kurus)
        return self._record(EntryType.PAYMENT, request, amount_kurus)

    def refund(self, request: Request, amount_kurus: int, history: list[LedgerEntry]) -> LedgerEntry:
        ensure_positive(amount_kurus)
        paid = sum(e.amount_kurus for e in history if e.type is EntryType.PAYMENT)
        refunded = sum(e.amount_kurus for e in history if e.type is EntryType.REFUND)
        if amount_kurus > paid - refunded:
            raise NothingToRefundError(f"Nothing left to refund for {request.reference}")
        return self._record(EntryType.REFUND, request, amount_kurus)

    def _record(
        self, type_: EntryType, request: Request, amount_kurus: int, card_id: str | None = None
    ) -> LedgerEntry:
        entry = LedgerEntry(
            entry_id=request.entry_id,
            user_id=self.user_id,
            type=type_,
            amount_kurus=amount_kurus,
            reference=request.reference,
            idempotency_key=request.idempotency_key,
            request_fingerprint=request.request_fingerprint,
            created_at=request.created_at,
            card_id=card_id,
        )
        self.balance_kurus += entry.signed_amount
        return entry


def ensure_positive(amount_kurus: int) -> None:
    if amount_kurus <= 0:
        raise InvalidAmountError("Amount must be positive")


def ensure_valid_top_up(amount_kurus: int) -> None:
    if not MIN_TOP_UP_KURUS <= amount_kurus <= MAX_TOP_UP_KURUS:
        raise InvalidAmountError(
            f"Top-ups must be between {MIN_TOP_UP_KURUS} and {MAX_TOP_UP_KURUS} kuruş"
        )
