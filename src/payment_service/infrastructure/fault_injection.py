import os
import random
import time
from collections.abc import Callable
from dataclasses import dataclass


class InjectedFaultError(Exception):
    pass


@dataclass(frozen=True)
class FaultSettings:
    failure_rate: float = 0.0
    latency_ms: int = 0

    @classmethod
    def from_env(cls) -> "FaultSettings":
        rate = float(os.environ.get("PAYMENT_FAILURE_RATE", "0") or 0)
        latency = int(os.environ.get("PAYMENT_LATENCY_MS", "0") or 0)
        return cls(failure_rate=min(max(rate, 0.0), 1.0), latency_ms=max(latency, 0))


class FaultInjector:
    def __init__(
        self,
        settings: FaultSettings,
        rng: Callable[[], float] = random.random,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings
        self._rng = rng
        self._sleep = sleep

    def apply(self) -> None:
        if self.settings.latency_ms:
            self._sleep(self.settings.latency_ms / 1000)
        if self.settings.failure_rate and self._rng() < self.settings.failure_rate:
            raise InjectedFaultError("Payment service is temporarily unavailable (injected fault)")
