from pitch_booking.application.ports import Clock, ReservationRepository
from pitch_booking.domain.reservation import Reservation


class PendingHoldExpiry:
    def __init__(self, reservations: ReservationRepository, clock: Clock) -> None:
        self._reservations = reservations
        self._clock = clock

    def refresh(self, reservations: list[Reservation]) -> list[Reservation]:
        now = self._clock.now()
        for reservation in reservations:
            if reservation.expire_if_due(now):
                self._reservations.save(reservation)
        return reservations

    def refresh_one(self, reservation: Reservation) -> Reservation:
        return self.refresh([reservation])[0]
