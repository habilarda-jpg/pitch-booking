from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import ALI, MONDAY, OWNER, at
from payment_service.app import create_app as create_payment_app
from payment_service.infrastructure.fault_injection import FaultInjector, FaultSettings
from payment_service.infrastructure.in_memory_store import InMemoryPaymentStore
from pitch_booking.bootstrap import build_container
from pitch_booking.domain.errors import PaymentDeclinedError
from pitch_booking.domain.reservation import ReservationStatus
from pitch_booking.infrastructure.http_payment_gateway import HttpPaymentGateway, payment_service_url

GOOD_CARD = "4242 4242 4242 4242"
DECLINED_CARD = "4000000000000002"


@pytest.fixture
def store() -> InMemoryPaymentStore:
    return InMemoryPaymentStore()


@pytest.fixture
def gateway(store) -> HttpPaymentGateway:
    app = create_payment_app(store=store, faults=FaultInjector(FaultSettings()))
    return HttpPaymentGateway(TestClient(app))


def test_charge_calls_payment_service_in_kurus_with_idempotency_key(gateway, store):
    payment_id = gateway.charge(Decimal("1560.00"), GOOD_CARD, "reservation-7")
    [payment] = store.all()
    assert payment.payment_id == payment_id
    assert payment.amount_kurus == 156000
    assert payment.idempotency_key == "reservation-7"
    assert payment.reference == "reservation-7"


def test_retrying_the_same_charge_never_charges_twice(gateway, store):
    first = gateway.charge(Decimal("1300"), GOOD_CARD, "reservation-1")
    second = gateway.charge(Decimal("1300"), GOOD_CARD, "reservation-1")
    assert first == second
    assert len(store.all()) == 1


def test_declined_card_maps_to_domain_error(gateway):
    with pytest.raises(PaymentDeclinedError, match="Insufficient funds"):
        gateway.charge(Decimal("1300"), DECLINED_CARD, "reservation-1")


def test_invalid_card_maps_to_domain_error(gateway):
    with pytest.raises(PaymentDeclinedError, match="invalid card"):
        gateway.charge(Decimal("1300"), "1234", "reservation-1")


def test_booking_pays_through_the_real_payment_service(gateway, store, clock):
    container = build_container(clock=clock, payment_gateway=gateway)
    pitch = container.pitch_service.register_pitch("Arena", owner_id=OWNER.user_id, hourly_price=Decimal("1000"))
    reservation = container.reservation_service.create_reservation(pitch.id, ALI, at(MONDAY, 20))
    container.reservation_service.pay(reservation.id, ALI.user_id, GOOD_CARD)
    assert reservation.status is ReservationStatus.CONFIRMED
    assert reservation.payment_reference == store.all()[0].payment_id


def test_request_shape_on_the_wire():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201, json={"payment_id": "PAY-1", "status": "APPROVED", "amount_kurus": 100, "reference": "r"})

    gateway = HttpPaymentGateway(httpx.Client(base_url="http://payments", transport=httpx.MockTransport(handler)))
    assert gateway.charge(Decimal("1"), GOOD_CARD, "reservation-3") == "PAY-1"
    assert seen[0].method == "POST"
    assert seen[0].url.path == "/v1/payments"
    assert seen[0].headers["Idempotency-Key"] == "reservation-3"


def test_payment_service_url_comes_from_env(monkeypatch):
    monkeypatch.delenv("PAYMENT_SERVICE_URL", raising=False)
    assert payment_service_url() == "http://localhost:8001"
    monkeypatch.setenv("PAYMENT_SERVICE_URL", "http://payments:9000")
    assert payment_service_url() == "http://payments:9000"
