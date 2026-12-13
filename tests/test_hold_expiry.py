from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from conftest import ALI, MONDAY, VELI, at, bearer
from fakes import FakePaymentGateway
from pitch_booking.api.app import create_app
from pitch_booking.bootstrap import build_container
from pitch_booking.domain.errors import InvalidStateTransitionError, SlotUnavailableError
from pitch_booking.domain.reservation import PENDING_HOLD, ReservationStatus
from pitch_booking.infrastructure.clock import FixedClock

GOOD_CARD = "4242424242424242"


@pytest.fixture
def hold(container, pitch):
    return container.reservation_service.create_reservation(pitch.id, ALI, at(MONDAY, 20))


def status_of(container, reservation):
    return container.reservation_service.get_reservation(reservation.id, reservation.customer_id).status


def test_hold_deadline_is_fifteen_minutes_after_creation(container, clock, hold):
    assert PENDING_HOLD == timedelta(minutes=15)
    assert hold.created_at == clock.now()
    assert hold.expires_at == clock.now() + timedelta(minutes=15)


def test_hold_is_still_pending_one_second_before_deadline(container, clock, hold):
    clock.advance(PENDING_HOLD - timedelta(seconds=1))
    assert status_of(container, hold) is ReservationStatus.PENDING


def test_hold_expires_exactly_at_deadline(container, clock, hold):
    clock.advance(PENDING_HOLD)
    assert status_of(container, hold) is ReservationStatus.EXPIRED


def test_expired_hold_frees_the_slot(container, clock, pitch, hold):
    with pytest.raises(SlotUnavailableError):
        container.reservation_service.create_reservation(pitch.id, VELI, at(MONDAY, 20))
    clock.advance(PENDING_HOLD)
    slots = container.availability_service.slots_for_day(pitch.id, MONDAY.date())
    assert next(s for s in slots if s.start == at(MONDAY, 20)).available
    other = container.reservation_service.create_reservation(pitch.id, VELI, at(MONDAY, 20))
    assert other.status is ReservationStatus.PENDING


def test_expired_hold_cannot_be_paid_and_bank_is_not_charged(container, clock, gateway, hold):
    clock.advance(PENDING_HOLD + timedelta(minutes=1))
    with pytest.raises(InvalidStateTransitionError, match="hold has expired"):
        container.reservation_service.pay(hold.id, ALI.user_id, GOOD_CARD)
    assert gateway.charges == []


def test_expired_hold_cannot_be_cancelled(container, clock, hold):
    clock.advance(PENDING_HOLD)
    with pytest.raises(InvalidStateTransitionError, match="hold has expired"):
        container.reservation_service.cancel(hold.id, ALI.user_id)


def test_confirmed_reservation_never_expires(container, clock, hold):
    container.reservation_service.pay(hold.id, ALI.user_id, GOOD_CARD)
    clock.advance(timedelta(days=30))
    assert status_of(container, hold) is ReservationStatus.CONFIRMED


def test_cancelled_reservation_stays_cancelled(container, clock, hold):
    container.reservation_service.cancel(hold.id, ALI.user_id)
    clock.advance(timedelta(hours=1))
    assert status_of(container, hold) is ReservationStatus.CANCELLED


def test_api_returns_deadline_and_409_for_expired_hold(clock):
    client = TestClient(create_app(build_container(seed=True, clock=clock, payment_gateway=FakePaymentGateway())))
    body = {"pitch_id": 1, "start": "2026-11-02T20:00:00"}
    created = client.post("/reservations", json=body, headers=bearer("a@b.com")).json()
    assert created["expires_at"] == "2026-11-01T12:15:00"
    clock.advance(PENDING_HOLD)
    assert client.get(f"/reservations/{created['id']}", headers=bearer("a@b.com")).json()["status"] == "EXPIRED"
    paid = client.post(f"/reservations/{created['id']}/pay", json={"card_number": GOOD_CARD}, headers=bearer("a@b.com"))
    assert paid.status_code == 409
    assert paid.json()["detail"] == "This reservation hold has expired"


def test_production_wiring_uses_the_system_clock():
    assert not isinstance(build_container().clock, FixedClock)
