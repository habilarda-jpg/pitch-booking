from itertools import count

from payment_service.application.ports import PaymentStore
from payment_service.domain.payment import Payment


class InMemoryPaymentStore(PaymentStore):
    def __init__(self) -> None:
        self._by_id: dict[str, Payment] = {}
        self._by_key: dict[str, Payment] = {}
        self._ids = count(1000)

    def next_id(self) -> str:
        return f"PAY-{next(self._ids)}"

    def save(self, payment: Payment) -> None:
        self._by_id[payment.payment_id] = payment
        self._by_key[payment.idempotency_key] = payment

    def get(self, payment_id: str) -> Payment | None:
        return self._by_id.get(payment_id)

    def find_by_idempotency_key(self, key: str) -> Payment | None:
        return self._by_key.get(key)

    def all(self) -> list[Payment]:
        return list(self._by_id.values())
