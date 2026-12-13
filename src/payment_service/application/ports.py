from abc import ABC, abstractmethod

from payment_service.domain.payment import Payment


class PaymentStore(ABC):
    @abstractmethod
    def next_id(self) -> str: ...

    @abstractmethod
    def save(self, payment: Payment) -> None: ...

    @abstractmethod
    def get(self, payment_id: str) -> Payment | None: ...

    @abstractmethod
    def find_by_idempotency_key(self, key: str) -> Payment | None: ...
