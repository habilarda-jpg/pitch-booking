from collections.abc import Callable
from dataclasses import dataclass

from payment_service.application.card_service import CardService
from payment_service.application.ports import Clock, WalletLedger
from payment_service.domain.bank import FakeBank
from payment_service.domain.errors import (
    CardDeclinedError,
    EntryNotFoundError,
    IdempotencyConflictError,
)
from payment_service.domain.user import UserId
from payment_service.domain.wallet import (
    LedgerEntry,
    Request,
    Wallet,
    ensure_valid_top_up,
    fingerprint,
)

RECENT_ENTRIES = 20


@dataclass(frozen=True)
class Receipt:
    entry: LedgerEntry
    balance_kurus: int
    replayed: bool


@dataclass(frozen=True)
class WalletStatement:
    balance_kurus: int
    entries: list[LedgerEntry]


class WalletService:
    def __init__(self, ledger: WalletLedger, cards: CardService, bank: FakeBank, clock: Clock) -> None:
        self._ledger = ledger
        self._cards = cards
        self._bank = bank
        self._clock = clock

    def statement(self, user_id: UserId, limit: int = RECENT_ENTRIES) -> WalletStatement:
        return WalletStatement(
            self._ledger.snapshot(user_id).balance_kurus, self._ledger.entries_for(user_id, limit)
        )

    def top_up(self, user_id: UserId, card_id: str, amount_kurus: int, key: str) -> Receipt:
        ensure_valid_top_up(amount_kurus)
        card = self._cards.owned_card(user_id, card_id)

        def record(wallet: Wallet, request: Request) -> LedgerEntry:
            decision = self._bank.charge(card.token, amount_kurus)
            if not decision.approved:
                raise CardDeclinedError(decision.reason)
            return wallet.top_up(request, amount_kurus, card.card_id)

        reference = f"top-up-{card.last4}"
        return self._write(user_id, key, fingerprint("TOP_UP", card_id, amount_kurus), reference, record)

    def pay(self, user_id: UserId, amount_kurus: int, reference: str, key: str) -> Receipt:
        return self._write(
            user_id,
            key,
            fingerprint("PAYMENT", amount_kurus, reference),
            reference,
            lambda wallet, request: wallet.pay(request, amount_kurus),
        )

    def refund(self, user_id: UserId, amount_kurus: int, reference: str, key: str) -> Receipt:
        return self._write(
            user_id,
            key,
            fingerprint("REFUND", amount_kurus, reference),
            reference,
            lambda wallet, request: wallet.refund(
                request, amount_kurus, self._ledger.entries_with_reference(user_id, reference)
            ),
        )

    def entry(self, entry_id: str) -> LedgerEntry:
        entry = self._ledger.get(entry_id)
        if entry is None:
            raise EntryNotFoundError(f"Payment {entry_id} not found")
        return entry

    def _write(
        self,
        user_id: UserId,
        key: str,
        request_fingerprint: str,
        reference: str,
        record: Callable[[Wallet, Request], LedgerEntry],
    ) -> Receipt:
        with self._ledger.locked_wallet(user_id) as wallet:
            existing = self._ledger.find_by_idempotency_key(user_id, key)
            if existing is not None:
                if existing.request_fingerprint != request_fingerprint:
                    raise IdempotencyConflictError(
                        "This Idempotency-Key was already used with a different request"
                    )
                return Receipt(existing, wallet.balance_kurus, replayed=True)
            request = Request(
                entry_id=self._ledger.next_entry_id(),
                reference=reference,
                idempotency_key=key,
                request_fingerprint=request_fingerprint,
                created_at=self._clock.now(),
            )
            entry = record(wallet, request)
            self._ledger.append(wallet, entry)
            return Receipt(entry, wallet.balance_kurus, replayed=False)
