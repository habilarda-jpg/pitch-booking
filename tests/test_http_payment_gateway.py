from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from payment_support import add_card, payment_client, payment_container, top_up

from conftest import ALI, MONDAY, OWNER, at
from pitch_booking.bootstrap import build_container
from pitch_booking.domain.errors import InsufficientBalanceError, PaymentUnavailableError
from pitch_booking.domain.reservation import ReservationStatus
from pitch_booking.infrastructure.http_payment_gateway import HttpPaymentGateway, payment_service_url


@pytest.fixture
def payments():
    return payment_container()


@pytest.fixture
def client(payments) -> TestClient:
    return payment_client(payments)


@pytest.fixture
def gateway(client) -> HttpPaymentGateway:
    return HttpPaymentGateway(client)


@pytest.fixture
def funded(client):
    card = add_card(client).json()
    top_up(client, card["card_id"], 200000)


def test_pay_debits_the_wallet_in_kurus_with_the_reservation_as_idempotency_key(gateway, payments, funded):
    entry_id = gateway.pay(ALI.user_id, Decimal("1560.00"), "reservation-7")
    payment = payments.wallet.entry(entry_id)
    assert (payment.amount_kurus, payment.idempotency_key, payment.reference) == (156000, "reservation-7", "reservation-7")
    assert payments.wallet.statement(ALI.user_id).balance_kurus == 44000


def test_retrying_the_same_payment_never_debits_twice(gateway, payments, funded):
    assert gateway.pay(ALI.user_id, Decimal("1300"), "reservation-1") == gateway.pay(ALI.user_id, Decimal("1300"), "reservation-1")
    assert payments.wallet.statement(ALI.user_id).balance_kurus == 70000


def test_insufficient_balance_carries_both_amounts_in_lira(gateway):
    with pytest.raises(InsufficientBalanceError) as raised:
        gateway.pay(ALI.user_id, Decimal("1560.00"), "reservation-1")
    assert (raised.value.balance, raised.value.required) == (Decimal("0.00"), Decimal("1560.00"))


def test_refund_returns_the_money(gateway, payments, funded):
    gateway.pay(ALI.user_id, Decimal("1560.00"), "reservation-7")
    gateway.refund(ALI.user_id, Decimal("1560.00"), "reservation-7")
    gateway.refund(ALI.user_id, Decimal("1560.00"), "reservation-7")
    assert payments.wallet.statement(ALI.user_id).balance_kurus == 200000


def test_wrong_service_token_is_treated_as_unavailable(client):
    with pytest.raises(PaymentUnavailableError):
        HttpPaymentGateway(client, internal_token="wrong").pay(ALI.user_id, Decimal("1"), "reservation-1")


def test_booking_pays_and_refunds_through_the_real_payment_service(gateway, payments, funded, clock):
    container = build_container(clock=clock, payment_gateway=gateway)
    pitch = container.pitch_service.register_pitch("Arena", owner_id=OWNER.user_id, hourly_price=Decimal("1000"))
    reservation = container.reservation_service.create_reservation(pitch.id, ALI, at(MONDAY, 20))
    container.reservation_service.pay(reservation.id, ALI.user_id)
    assert reservation.status is ReservationStatus.CONFIRMED
    assert payments.wallet.statement(ALI.user_id).balance_kurus == 70000
    container.reservation_service.cancel(reservation.id, ALI.user_id)
    statement = payments.wallet.statement(ALI.user_id)
    assert statement.balance_kurus == 200000
    assert [e.type.value for e in statement.entries] == ["REFUND", "PAYMENT", "TOP_UP"]


def test_request_shape_on_the_wire():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201, json={"entry_id": "TXN-1", "type": "PAYMENT"})

    gateway = HttpPaymentGateway(httpx.Client(base_url="http://payments", transport=httpx.MockTransport(handler)), "secret")
    assert gateway.pay(ALI.user_id, Decimal("1"), "reservation-3") == "TXN-1"
    assert seen[0].url.path == "/v1/payments"
    assert seen[0].headers["Idempotency-Key"] == "reservation-3"
    assert seen[0].headers["X-Internal-Token"] == "secret"
    assert "card_number" not in seen[0].content.decode()


def test_payment_service_url_comes_from_env(monkeypatch):
    monkeypatch.delenv("PAYMENT_SERVICE_URL", raising=False)
    assert payment_service_url() == "http://localhost:8001"
    monkeypatch.setenv("PAYMENT_SERVICE_URL", "http://payments:9000")
    assert payment_service_url() == "http://payments:9000"
