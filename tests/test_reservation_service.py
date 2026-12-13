from decimal import Decimal

import pytest

from conftest import ALI, MONDAY, OWNER, VELI, at
from pitch_booking.domain.errors import (
    InvalidStateTransitionError,
    NotFoundError,
    InsufficientBalanceError,
    PaymentUnavailableError,
    PermissionDeniedError,
)
from pitch_booking.domain.reservation import ReservationStatus



@pytest.fixture
def reservation(container, pitch):
    return container.reservation_service.create_reservation(pitch.id, ALI, at(MONDAY, 20))


def test_create_reservation_prices_it_and_notifies_observers(container, reservation):
    assert reservation.price == Decimal("1300.00")
    assert reservation.status is ReservationStatus.PENDING
    assert container.email_notifier.outbox[-1].to == "ali@example.com"
    assert container.audit_log.entries == [f"ReservationCreated reservation={reservation.id}"]


def test_pay_charges_through_gateway_and_confirms(container, gateway, reservation):
    container.reservation_service.pay(reservation.id, ALI.user_id)
    assert reservation.status is ReservationStatus.CONFIRMED
    assert reservation.payment_reference == gateway.charges[0].payment_id
    assert gateway.charges[0].amount == Decimal("1300.00")
    assert gateway.charges[0].reference == f"reservation-{reservation.id}"
    assert container.email_notifier.outbox[-1].subject == "Reservation confirmed"


def test_insufficient_balance_keeps_reservation_pending(container, gateway, reservation):
    gateway.set_balance(ALI.user_id, Decimal("1000"))
    with pytest.raises(InsufficientBalanceError) as raised:
        container.reservation_service.pay(reservation.id, ALI.user_id)
    assert (raised.value.balance, raised.value.required) == (Decimal("1000"), Decimal("1300.00"))
    assert reservation.status is ReservationStatus.PENDING
    assert gateway.charges == []


def test_cancelling_a_confirmed_reservation_refunds_it(container, gateway, reservation):
    container.reservation_service.pay(reservation.id, ALI.user_id)
    container.reservation_service.cancel(reservation.id, ALI.user_id)
    assert [(r.user_id, r.amount, r.reference) for r in gateway.refunds] == [
        (ALI.user_id, Decimal("1300.00"), f"reservation-{reservation.id}")
    ]
    assert gateway.balances[ALI.user_id] == Decimal("10000.00")


def test_cancelling_a_pending_reservation_refunds_nothing(container, gateway, reservation):
    container.reservation_service.cancel(reservation.id, ALI.user_id)
    assert gateway.refunds == []


def test_refund_outage_keeps_the_reservation_confirmed(container, gateway, reservation):
    container.reservation_service.pay(reservation.id, ALI.user_id)

    def unavailable(*args):
        raise PaymentUnavailableError("down")

    gateway.refund = unavailable
    with pytest.raises(PaymentUnavailableError):
        container.reservation_service.cancel(reservation.id, ALI.user_id)
    assert container.reservation_service.get_reservation(reservation.id, ALI.user_id).status is ReservationStatus.CONFIRMED


def test_paying_cancelled_reservation_never_reaches_the_bank(container, gateway, reservation):
    container.reservation_service.cancel(reservation.id, ALI.user_id)
    with pytest.raises(InvalidStateTransitionError):
        container.reservation_service.pay(reservation.id, ALI.user_id)
    assert gateway.charges == []


def test_cancel_publishes_event(container, reservation):
    container.reservation_service.cancel(reservation.id, ALI.user_id)
    assert container.audit_log.entries[-1] == f"ReservationCancelled reservation={reservation.id}"
    assert container.email_notifier.outbox[-1].subject == "Reservation cancelled"


def test_unknown_ids_raise_not_found(container, pitch):
    with pytest.raises(NotFoundError):
        container.reservation_service.create_reservation(999, ALI, at(MONDAY, 10))
    with pytest.raises(NotFoundError):
        container.reservation_service.pay(999, ALI.user_id)


def test_only_owner_can_change_price(container, pitch):
    with pytest.raises(PermissionDeniedError):
        container.pitch_service.change_price(pitch.id, owner_id=VELI.user_id, new_price=Decimal("1"))
    container.pitch_service.change_price(pitch.id, owner_id=OWNER.user_id, new_price=Decimal("1500"))
    r = container.reservation_service.create_reservation(pitch.id, ALI, at(MONDAY, 10))
    assert r.price == Decimal("1500.00")
