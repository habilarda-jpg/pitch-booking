from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

from pitch_booking.application.ports import UnitOfWork


class InMemoryUnitOfWork(UnitOfWork):
    def __init__(self) -> None:
        self._guard = Lock()
        self._locks: dict[int, Lock] = {}

    @contextmanager
    def locking_pitch(self, pitch_id: int) -> Iterator[None]:
        with self._guard:
            lock = self._locks.setdefault(pitch_id, Lock())
        with lock:
            yield
