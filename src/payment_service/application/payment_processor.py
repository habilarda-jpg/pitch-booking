from threading import Lock

from payment_service.application.ports import PaymentStore
from payment_service.domain.bank import FakeBank
from payment_service.domain.errors import (
    CardDeclinedError,
    IdempotencyConflictError,
    PaymentNotFoundError,
)
from payment_service.domain.payment import ChargeRequest, Payment, PaymentStatus


class PaymentProcessor:
    def __init__(self, store: PaymentStore, bank: FakeBank) -> None:
        self._store = store
        self._bank = bank
        self._lock = Lock()

    def charge(self, idempotency_key: str, request: ChargeRequest) -> tuple[Payment, bool]:
        with self._lock:
            existing = self._store.find_by_idempotency_key(idempotency_key)
            if existing is not None:
                if existing.request_fingerprint != request.fingerprint():
                    raise IdempotencyConflictError(
                        "This Idempotency-Key was already used with a different request"
                    )
                return existing, True
            decision = self._bank.authorize(request.card_number, request.amount_kurus)
            if not decision.approved:
                raise CardDeclinedError(decision.reason)
            payment = Payment(
                payment_id=self._store.next_id(),
                idempotency_key=idempotency_key,
                request_fingerprint=request.fingerprint(),
                amount_kurus=request.amount_kurus,
                reference=request.reference,
                card_last4=request.card_number[-4:],
                status=PaymentStatus.APPROVED,
            )
            self._store.save(payment)
            return payment, False

    def get(self, payment_id: str) -> Payment:
        payment = self._store.get(payment_id)
        if payment is None:
            raise PaymentNotFoundError(f"Payment {payment_id} not found")
        return payment
