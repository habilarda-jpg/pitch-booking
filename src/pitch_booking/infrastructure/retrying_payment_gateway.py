import time
from collections.abc import Callable
from decimal import Decimal

from pitch_booking.application.ports import PaymentGateway
from pitch_booking.domain.errors import PaymentUnavailableError
from pitch_booking.domain.user import UserId


class RetryingPaymentGateway(PaymentGateway):
    def __init__(
        self,
        inner: PaymentGateway,
        max_attempts: int = 3,
        base_backoff_seconds: float = 0.2,
        budget_seconds: float = 3.0,
        attempt_timeout_seconds: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._inner = inner
        self._max_attempts = max_attempts
        self._base_backoff = base_backoff_seconds
        self._budget = budget_seconds
        self._attempt_timeout = attempt_timeout_seconds
        self._sleep = sleep
        self._monotonic = monotonic

    def pay(self, user_id: UserId, amount: Decimal, reference: str) -> str:
        return self._with_retry(lambda: self._inner.pay(user_id, amount, reference))

    def refund(self, user_id: UserId, amount: Decimal, reference: str) -> str:
        return self._with_retry(lambda: self._inner.refund(user_id, amount, reference))

    def _with_retry(self, call: Callable[[], str]) -> str:
        started = self._monotonic()
        for attempt in range(1, self._max_attempts + 1):
            try:
                return call()
            except PaymentUnavailableError:
                backoff = self._base_backoff * 2 ** (attempt - 1)
                if attempt == self._max_attempts or not self._fits_budget(started, backoff):
                    raise
                self._sleep(backoff)
        raise AssertionError("unreachable")

    def _fits_budget(self, started: float, backoff: float) -> bool:
        elapsed = self._monotonic() - started
        return elapsed + backoff + self._attempt_timeout <= self._budget
