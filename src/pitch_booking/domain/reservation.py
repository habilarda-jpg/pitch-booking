from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pitch_booking.domain.errors import InvalidStateTransitionError
from pitch_booking.domain.user import UserId


class ReservationStatus(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


PENDING_HOLD = timedelta(minutes=15)


class ReservationState:
    status: ReservationStatus
    blocks_slot: bool = True

    def ensure_can_confirm(self) -> None:
        raise InvalidStateTransitionError(f"Cannot confirm a {self.status} reservation")

    def ensure_can_cancel(self) -> None:
        raise InvalidStateTransitionError(f"Cannot cancel a {self.status} reservation")

    def confirm(self) -> ReservationState:
        self.ensure_can_confirm()
        return ConfirmedState()

    def cancel(self) -> ReservationState:
        self.ensure_can_cancel()
        return CancelledState()

    def expire(self) -> ReservationState:
        return self


class PendingState(ReservationState):
    status = ReservationStatus.PENDING

    def ensure_can_confirm(self) -> None:
        pass

    def ensure_can_cancel(self) -> None:
        pass

    def expire(self) -> ReservationState:
        return ExpiredState()


class ConfirmedState(ReservationState):
    status = ReservationStatus.CONFIRMED

    def ensure_can_cancel(self) -> None:
        pass


class CancelledState(ReservationState):
    status = ReservationStatus.CANCELLED
    blocks_slot = False


class ExpiredState(ReservationState):
    status = ReservationStatus.EXPIRED
    blocks_slot = False

    def ensure_can_confirm(self) -> None:
        raise InvalidStateTransitionError("This reservation hold has expired")

    def ensure_can_cancel(self) -> None:
        raise InvalidStateTransitionError("This reservation hold has expired")


STATE_BY_STATUS: dict[ReservationStatus, type[ReservationState]] = {
    state.status: state for state in (PendingState, ConfirmedState, CancelledState, ExpiredState)
}


@dataclass
class Reservation:
    id: int
    pitch_id: int
    customer_id: UserId
    customer_email: str
    start: datetime
    hours: int
    price: Decimal
    created_at: datetime
    payment_reference: str | None = None
    _state: ReservationState = field(default_factory=PendingState, repr=False)

    @classmethod
    def restore(cls, status: ReservationStatus, **fields: Any) -> Reservation:
        return cls(**fields, _state=STATE_BY_STATUS[status]())

    @property
    def status(self) -> ReservationStatus:
        return self._state.status

    @property
    def end(self) -> datetime:
        return self.start + timedelta(hours=self.hours)

    @property
    def expires_at(self) -> datetime:
        return self.created_at + PENDING_HOLD

    def belongs_to(self, user_id: UserId) -> bool:
        return user_id == self.customer_id

    @property
    def is_active(self) -> bool:
        return self._state.blocks_slot

    def overlaps(self, start: datetime, end: datetime) -> bool:
        return self.is_active and start < self.end and self.start < end

    @property
    def is_paid(self) -> bool:
        return self.status is ReservationStatus.CONFIRMED

    def ensure_can_confirm(self) -> None:
        self._state.ensure_can_confirm()

    def ensure_can_cancel(self) -> None:
        self._state.ensure_can_cancel()

    def confirm(self, payment_reference: str) -> None:
        self._state = self._state.confirm()
        self.payment_reference = payment_reference

    def cancel(self) -> None:
        self._state = self._state.cancel()

    def expire_if_due(self, now: datetime) -> bool:
        if now < self.expires_at:
            return False
        previous = self._state
        self._state = self._state.expire()
        return self._state is not previous
