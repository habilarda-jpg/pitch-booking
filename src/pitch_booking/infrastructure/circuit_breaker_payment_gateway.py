import time
from collections.abc import Callable
from decimal import Decimal
from enum import StrEnum
from threading import Lock

from pitch_booking.application.ports import PaymentGateway
from pitch_booking.domain.errors import PaymentUnavailableError
from pitch_booking.domain.user import UserId
from pitch_booking.infrastructure.http_payment_gateway import UNAVAILABLE_MESSAGE


class BreakerState(StrEnum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreakerPaymentGateway(PaymentGateway):
    def __init__(
        self,
        inner: PaymentGateway,
        failure_threshold: int = 3,
        cooldown_seconds: float = 30.0,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._inner = inner
        self._failure_threshold = failure_threshold
        self._cooldown = cooldown_seconds
        self._monotonic = monotonic
        self._lock = Lock()
        self.state = BreakerState.CLOSED
        self._failures = 0
        self._opened_at = 0.0

    def pay(self, user_id: UserId, amount: Decimal, reference: str) -> str:
        return self._guarded(lambda: self._inner.pay(user_id, amount, reference))

    def refund(self, user_id: UserId, amount: Decimal, reference: str) -> str:
        return self._guarded(lambda: self._inner.refund(user_id, amount, reference))

    def _guarded(self, call: Callable[[], str]) -> str:
        self._before_call()
        try:
            result = call()
        except PaymentUnavailableError:
            self._on_failure()
            raise
        except Exception:
            self._on_success()
            raise
        self._on_success()
        return result

    def _before_call(self) -> None:
        with self._lock:
            if self.state is BreakerState.HALF_OPEN:
                raise PaymentUnavailableError(UNAVAILABLE_MESSAGE)
            if self.state is BreakerState.OPEN:
                if self._monotonic() - self._opened_at < self._cooldown:
                    raise PaymentUnavailableError(UNAVAILABLE_MESSAGE)
                self.state = BreakerState.HALF_OPEN

    def _on_success(self) -> None:
        with self._lock:
            self.state = BreakerState.CLOSED
            self._failures = 0

    def _on_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self.state is BreakerState.HALF_OPEN or self._failures >= self._failure_threshold:
                self.state = BreakerState.OPEN
                self._opened_at = self._monotonic()
