from datetime import datetime

from pitch_booking.application.event_publisher import EventPublisher
from pitch_booking.application.hold_expiry import PendingHoldExpiry
from pitch_booking.application.ports import (
    AuthenticatedUser,
    Clock,
    PaymentGateway,
    PitchRepository,
    ReservationRepository,
    UnitOfWork,
)
from pitch_booking.domain.errors import NotFoundError, SlotUnavailableError
from pitch_booking.domain.events import (
    ReservationCancelled,
    ReservationConfirmed,
    ReservationCreated,
)
from pitch_booking.domain.factories import ReservationFactory
from pitch_booking.domain.reservation import Reservation
from pitch_booking.domain.user import UserId


def payment_reference_for(reservation: Reservation) -> str:
    return f"reservation-{reservation.id}"


class ReservationService:
    def __init__(
        self,
        pitches: PitchRepository,
        reservations: ReservationRepository,
        factory: ReservationFactory,
        payment_gateway: PaymentGateway,
        publisher: EventPublisher,
        clock: Clock,
        unit_of_work: UnitOfWork,
    ) -> None:
        self._pitches = pitches
        self._unit_of_work = unit_of_work
        self._reservations = reservations
        self._factory = factory
        self._payment_gateway = payment_gateway
        self._publisher = publisher
        self._clock = clock
        self._expiry = PendingHoldExpiry(reservations, clock)

    def create_reservation(
        self, pitch_id: int, customer: AuthenticatedUser, start: datetime, hours: int = 1
    ) -> Reservation:
        with self._unit_of_work.locking_pitch(pitch_id):
            pitch = self._pitches.get(pitch_id)
            reservation = self._factory.create(
                self._reservations.next_id(),
                pitch,
                customer.user_id,
                customer.email,
                start,
                hours,
                self._clock.now(),
            )
            existing = self._expiry.refresh(self._reservations.list_for_pitch(pitch_id))
            if any(r.overlaps(reservation.start, reservation.end) for r in existing):
                raise SlotUnavailableError("Slot already booked")
            self._reservations.save(reservation)
        self._publisher.publish(ReservationCreated(reservation))
        return reservation

    def get_reservation(self, reservation_id: int, customer_id: UserId) -> Reservation:
        return self._load(reservation_id, customer_id)

    def list_for_customer(self, customer_id: UserId) -> list[Reservation]:
        return self._expiry.refresh(self._reservations.list_for_customer(customer_id))

    def pay(self, reservation_id: int, customer_id: UserId) -> Reservation:
        reservation = self._load(reservation_id, customer_id)
        reservation.ensure_can_confirm()
        transaction_id = self._payment_gateway.pay(
            customer_id, reservation.price, payment_reference_for(reservation)
        )
        reservation.confirm(transaction_id)
        self._reservations.save(reservation)
        self._publisher.publish(ReservationConfirmed(reservation))
        return reservation

    def cancel(self, reservation_id: int, customer_id: UserId) -> Reservation:
        reservation = self._load(reservation_id, customer_id)
        reservation.ensure_can_cancel()
        if reservation.is_paid:
            self._payment_gateway.refund(
                customer_id, reservation.price, payment_reference_for(reservation)
            )
        reservation.cancel()
        self._reservations.save(reservation)
        self._publisher.publish(ReservationCancelled(reservation))
        return reservation

    def _load(self, reservation_id: int, customer_id: UserId) -> Reservation:
        reservation = self._reservations.get(reservation_id)
        if not reservation.belongs_to(customer_id):
            raise NotFoundError(f"Reservation {reservation_id} not found")
        return self._expiry.refresh_one(reservation)
