from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import MONDAY, at
from fakes import FakePaymentGateway
from pitch_booking.api.app import create_app
from pitch_booking.bootstrap import build_container
from pitch_booking.domain.errors import PaymentDeclinedError, PaymentUnavailableError
from pitch_booking.domain.reservation import ReservationStatus
from pitch_booking.infrastructure.http_payment_gateway import BreakerState, HttpPaymentGateway

CARD = "4242424242424242"
APPROVED = {"payment_id": "PAY-1", "status": "APPROVED", "amount_kurus": 100, "reference": "r"}


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class ScriptedPaymentService:
    def __init__(self, *outcomes) -> None:
        self.outcomes = list(outcomes)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        status, body = outcome
        return httpx.Response(status, json=body)


TIMEOUT = httpx.ReadTimeout("timed out")
REFUSED = httpx.ConnectError("connection refused")
DOWN = (503, {"detail": "down", "code": "UNAVAILABLE"})
OK = (201, APPROVED)


@pytest.fixture
def fake_time() -> FakeTime:
    return FakeTime()


def make_gateway(service: ScriptedPaymentService, fake_time: FakeTime) -> HttpPaymentGateway:
    client = httpx.Client(base_url="http://payments", transport=httpx.MockTransport(service))
    return HttpPaymentGateway(client, sleep=fake_time.sleep, monotonic=fake_time.monotonic)


def charge(gateway: HttpPaymentGateway) -> str:
    return gateway.charge(Decimal("1"), CARD, "reservation-1")


@pytest.mark.parametrize("transient", [DOWN, TIMEOUT, REFUSED])
def test_retries_transient_failures_with_exponential_backoff(fake_time, transient):
    service = ScriptedPaymentService(transient, transient, OK)
    assert charge(make_gateway(service, fake_time)) == "PAY-1"
    assert len(service.requests) == 3
    assert fake_time.sleeps == [0.2, 0.4]


def test_every_attempt_sends_the_same_idempotency_key(fake_time):
    service = ScriptedPaymentService(TIMEOUT, OK)
    charge(make_gateway(service, fake_time))
    assert [r.headers["Idempotency-Key"] for r in service.requests] == ["reservation-1"] * 2


def test_decline_is_not_retried(fake_time):
    service = ScriptedPaymentService((402, {"detail": "Insufficient funds", "code": "DECLINED"}))
    with pytest.raises(PaymentDeclinedError):
        charge(make_gateway(service, fake_time))
    assert len(service.requests) == 1
    assert fake_time.sleeps == []


def test_other_client_errors_are_not_retried(fake_time):
    service = ScriptedPaymentService((422, {"detail": []}))
    with pytest.raises(PaymentDeclinedError):
        charge(make_gateway(service, fake_time))
    assert len(service.requests) == 1


def test_gives_up_after_three_attempts_with_unavailable_error(fake_time):
    service = ScriptedPaymentService(DOWN)
    gateway = make_gateway(service, fake_time)
    with pytest.raises(PaymentUnavailableError, match="temporarily unavailable"):
        charge(gateway)
    assert len(service.requests) == 3
    assert gateway.state is BreakerState.CLOSED


def test_breaker_opens_after_three_failed_calls_and_fails_fast(fake_time):
    service = ScriptedPaymentService(DOWN)
    gateway = make_gateway(service, fake_time)
    for _ in range(3):
        with pytest.raises(PaymentUnavailableError):
            charge(gateway)
    assert gateway.state is BreakerState.OPEN
    calls_before = len(service.requests)
    sleeps_before = len(fake_time.sleeps)
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    assert len(service.requests) == calls_before
    assert len(fake_time.sleeps) == sleeps_before


def test_breaker_half_opens_after_cooldown_and_closes_on_success(fake_time):
    service = ScriptedPaymentService(DOWN)
    gateway = make_gateway(service, fake_time)
    for _ in range(3):
        with pytest.raises(PaymentUnavailableError):
            charge(gateway)
    fake_time.now += 29
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    fake_time.now += 1
    service.outcomes = [OK]
    assert charge(gateway) == "PAY-1"
    assert gateway.state is BreakerState.CLOSED


def test_failed_trial_call_reopens_the_breaker(fake_time):
    service = ScriptedPaymentService(DOWN)
    gateway = make_gateway(service, fake_time)
    for _ in range(3):
        with pytest.raises(PaymentUnavailableError):
            charge(gateway)
    fake_time.now += 30
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    assert gateway.state is BreakerState.OPEN
    requests = len(service.requests)
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    assert len(service.requests) == requests


def test_success_resets_the_failure_count(fake_time):
    service = ScriptedPaymentService(DOWN)
    gateway = make_gateway(service, fake_time)
    for _ in range(2):
        with pytest.raises(PaymentUnavailableError):
            charge(gateway)
    service.outcomes = [OK]
    charge(gateway)
    service.outcomes = [DOWN]
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    assert gateway.state is BreakerState.CLOSED


def test_payment_outage_returns_503_and_keeps_reservation_pending(fake_time):
    gateway = make_gateway(ScriptedPaymentService(REFUSED), fake_time)
    client = TestClient(create_app(build_container(seed=True, payment_gateway=gateway)))
    assert client.get("/pitches").status_code == 200
    assert client.get("/pitches/1/slots", params={"day": "2027-01-04"}).status_code == 200
    created = client.post(
        "/reservations",
        json={"pitch_id": 1, "customer_email": "a@b.com", "start": "2027-01-04T20:00:00"},
    )
    assert created.status_code == 201
    paid = client.post(f"/reservations/{created.json()['id']}/pay", json={"card_number": CARD})
    assert paid.status_code == 503
    assert paid.json()["detail"] == "Payment service is temporarily unavailable, please try again"
    assert client.get(f"/reservations/{created.json()['id']}").json()["status"] == "PENDING"


class FlakyGateway(FakePaymentGateway):
    def __init__(self) -> None:
        super().__init__()
        self.outage = True

    def charge(self, amount, card_number, reference):
        if self.outage:
            raise PaymentUnavailableError("down")
        return super().charge(amount, card_number, reference)


def test_user_can_retry_after_outage(clock):
    gateway = FlakyGateway()
    container = build_container(clock=clock, payment_gateway=gateway)
    pitch = container.pitch_service.register_pitch("Arena", owner_id=1, hourly_price=Decimal("1000"))
    r = container.reservation_service.create_reservation(pitch.id, "a@b.com", at(MONDAY, 20))
    with pytest.raises(PaymentUnavailableError):
        container.reservation_service.pay(r.id, CARD)
    assert r.status is ReservationStatus.PENDING
    gateway.outage = False
    container.reservation_service.pay(r.id, CARD)
    assert r.status is ReservationStatus.CONFIRMED
    assert len(gateway.charges) == 1


def test_worst_case_latency_when_every_attempt_times_out(fake_time):
    def hang(request: httpx.Request) -> httpx.Response:
        fake_time.now += HttpPaymentGateway.TIMEOUT_SECONDS
        raise httpx.ReadTimeout("timed out")

    client = httpx.Client(base_url="http://payments", transport=httpx.MockTransport(hang))
    gateway = HttpPaymentGateway(client, sleep=fake_time.sleep, monotonic=fake_time.monotonic)
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    assert fake_time.now == pytest.approx(6.6)
