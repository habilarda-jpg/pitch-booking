from fastapi import APIRouter

from pitch_booking.api.controllers.dependencies import ContainerDep, CurrentUser
from pitch_booking.api.views.pitch_views import PitchView
from pitch_booking.api.views.reservation_views import ReservationView

router = APIRouter(prefix="/me", tags=["me"])


@router.get("/reservations", response_model=list[ReservationView])
def my_reservations(user: CurrentUser, c: ContainerDep) -> list[ReservationView]:
    reservations = c.reservation_service.list_for_customer(user.user_id)
    return [ReservationView.of(r) for r in sorted(reservations, key=lambda r: r.start)]


@router.get("/pitches", response_model=list[PitchView])
def my_pitches(user: CurrentUser, c: ContainerDep) -> list[PitchView]:
    return [PitchView.of(p) for p in c.pitch_service.list_owned_by(user.user_id)]
