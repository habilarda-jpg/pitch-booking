from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from pitch_booking.domain.reservation import Reservation


class ReservationCreateRequest(BaseModel):
    pitch_id: int
    start: datetime
    hours: int = 1


class InsufficientBalanceView(BaseModel):
    detail: str
    code: str
    balance: Decimal
    required: Decimal


class ReservationView(BaseModel):
    id: int
    pitch_id: int
    customer_email: str
    start: datetime
    end: datetime
    hours: int
    price: Decimal
    status: str
    payment_reference: str | None
    created_at: datetime
    expires_at: datetime

    @classmethod
    def of(cls, r: Reservation) -> "ReservationView":
        return cls(
            id=r.id,
            pitch_id=r.pitch_id,
            customer_email=r.customer_email,
            start=r.start,
            end=r.end,
            hours=r.hours,
            price=r.price,
            status=r.status.value,
            payment_reference=r.payment_reference,
            created_at=r.created_at,
            expires_at=r.expires_at,
        )
