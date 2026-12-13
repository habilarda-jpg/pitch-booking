from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from pitch_booking.domain.pitch import Pitch
from pitch_booking.domain.slot import Slot


class PitchCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    hourly_price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class PriceUpdateRequest(BaseModel):
    hourly_price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class PitchView(BaseModel):
    id: int
    name: str
    hourly_price: Decimal

    @classmethod
    def of(cls, pitch: Pitch) -> "PitchView":
        return cls(id=pitch.id, name=pitch.name, hourly_price=pitch.hourly_price)


class SlotView(BaseModel):
    start: datetime
    end: datetime
    price: Decimal
    available: bool

    @classmethod
    def of(cls, slot: Slot) -> "SlotView":
        return cls(start=slot.start, end=slot.end, price=slot.price, available=slot.available)
