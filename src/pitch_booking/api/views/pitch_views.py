from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from pitch_booking.domain.pitch import Pitch
from pitch_booking.domain.slot import Slot


class PitchCreateRequest(BaseModel):
    name: str = Field(min_length=1)
    owner_id: int
    hourly_price: Decimal = Field(gt=0)


class PriceUpdateRequest(BaseModel):
    owner_id: int
    hourly_price: Decimal = Field(gt=0)


class PitchView(BaseModel):
    id: int
    name: str
    owner_id: int
    hourly_price: Decimal

    @classmethod
    def of(cls, pitch: Pitch) -> "PitchView":
        return cls(
            id=pitch.id, name=pitch.name, owner_id=pitch.owner_id, hourly_price=pitch.hourly_price
        )


class SlotView(BaseModel):
    start: datetime
    end: datetime
    price: Decimal
    available: bool

    @classmethod
    def of(cls, slot: Slot) -> "SlotView":
        return cls(start=slot.start, end=slot.end, price=slot.price, available=slot.available)
