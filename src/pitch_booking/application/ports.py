from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from pitch_booking.domain.events import ReservationEvent
from pitch_booking.domain.pitch import Pitch
from pitch_booking.domain.reservation import Reservation
from pitch_booking.domain.user import UserId


class PitchRepository(ABC):
    @abstractmethod
    def next_id(self) -> int: ...

    @abstractmethod
    def save(self, pitch: Pitch) -> None: ...

    @abstractmethod
    def get(self, pitch_id: int) -> Pitch: ...

    @abstractmethod
    def list_all(self) -> list[Pitch]: ...

    @abstractmethod
    def list_for_owner(self, owner_id: UserId) -> list[Pitch]: ...


class ReservationRepository(ABC):
    @abstractmethod
    def next_id(self) -> int: ...

    @abstractmethod
    def save(self, reservation: Reservation) -> None: ...

    @abstractmethod
    def get(self, reservation_id: int) -> Reservation: ...

    @abstractmethod
    def list_for_pitch(self, pitch_id: int) -> list[Reservation]: ...

    @abstractmethod
    def list_for_customer(self, customer_id: UserId) -> list[Reservation]: ...


class UnitOfWork(ABC):
    @abstractmethod
    def locking_pitch(self, pitch_id: int) -> AbstractContextManager[None]: ...


class PaymentGateway(ABC):
    @abstractmethod
    def pay(self, user_id: UserId, amount: Decimal, reference: str) -> str: ...

    @abstractmethod
    def refund(self, user_id: UserId, amount: Decimal, reference: str) -> str: ...


class Clock(ABC):
    @abstractmethod
    def now(self) -> datetime: ...


class ReservationObserver(ABC):
    @abstractmethod
    def notify(self, event: ReservationEvent) -> None: ...


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: UserId
    email: str


class AuthenticationError(Exception):
    pass


class TokenVerifier(ABC):
    @abstractmethod
    def verify(self, token: str) -> AuthenticatedUser: ...
