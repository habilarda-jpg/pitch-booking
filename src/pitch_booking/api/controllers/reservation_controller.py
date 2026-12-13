from fastapi import APIRouter, status

from pitch_booking.api.controllers.dependencies import ContainerDep, CurrentUser
from pitch_booking.api.views.reservation_views import (
    InsufficientBalanceView,
    ReservationCreateRequest,
    ReservationView,
)

router = APIRouter(prefix="/reservations", tags=["reservations"])


@router.post("", response_model=ReservationView, status_code=status.HTTP_201_CREATED)
def create_reservation(
    body: ReservationCreateRequest, user: CurrentUser, c: ContainerDep
) -> ReservationView:
    reservation = c.reservation_service.create_reservation(
        body.pitch_id, user, body.start, body.hours
    )
    return ReservationView.of(reservation)


@router.get("/{reservation_id}", response_model=ReservationView)
def get_reservation(reservation_id: int, user: CurrentUser, c: ContainerDep) -> ReservationView:
    return ReservationView.of(c.reservation_service.get_reservation(reservation_id, user.user_id))


@router.post(
    "/{reservation_id}/pay",
    response_model=ReservationView,
    responses={402: {"model": InsufficientBalanceView}},
)
def pay_reservation(reservation_id: int, user: CurrentUser, c: ContainerDep) -> ReservationView:
    return ReservationView.of(c.reservation_service.pay(reservation_id, user.user_id))


@router.post("/{reservation_id}/cancel", response_model=ReservationView)
def cancel_reservation(reservation_id: int, user: CurrentUser, c: ContainerDep) -> ReservationView:
    return ReservationView.of(c.reservation_service.cancel(reservation_id, user.user_id))
