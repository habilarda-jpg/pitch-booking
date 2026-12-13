from datetime import date

from fastapi import APIRouter, status

from pitch_booking.api.controllers.dependencies import ContainerDep, CurrentUser
from pitch_booking.api.views.pitch_views import (
    PitchCreateRequest,
    PitchView,
    PriceUpdateRequest,
    SlotView,
)

router = APIRouter(prefix="/pitches", tags=["pitches"])


@router.get("", response_model=list[PitchView])
def list_pitches(c: ContainerDep) -> list[PitchView]:
    return [PitchView.of(p) for p in c.pitch_service.list_pitches()]


@router.post("", response_model=PitchView, status_code=status.HTTP_201_CREATED)
def create_pitch(body: PitchCreateRequest, user: CurrentUser, c: ContainerDep) -> PitchView:
    return PitchView.of(c.pitch_service.register_pitch(body.name, user.user_id, body.hourly_price))


@router.patch("/{pitch_id}/price", response_model=PitchView)
def change_price(
    pitch_id: int, body: PriceUpdateRequest, user: CurrentUser, c: ContainerDep
) -> PitchView:
    return PitchView.of(c.pitch_service.change_price(pitch_id, user.user_id, body.hourly_price))


@router.get("/{pitch_id}/slots", response_model=list[SlotView])
def list_slots(pitch_id: int, day: date, c: ContainerDep) -> list[SlotView]:
    return [SlotView.of(s) for s in c.availability_service.slots_for_day(pitch_id, day)]
