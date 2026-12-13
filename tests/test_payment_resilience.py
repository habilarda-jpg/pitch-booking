from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import ALI, MONDAY, OWNER, at, bearer
from fakes import FakePaymentGateway
from pitch_booking.api.app import create_app
from pitch_booking.application.ports import PaymentGateway
from pitch_booking.bootstrap import build_container, resilient_payment_gateway
from pitch_booking.domain.errors import (
    InsufficientBalanceError,
    PaymentDeclinedError,
    PaymentUnavailableError,
)
from pitch_booking.domain.reservation import ReservationStatus
from pitch_booking.domain.user import UserId
from pitch_booking.infrastructure.circuit_breaker_payment_gateway import (
    BreakerState,
    CircuitBreakerPaymentGateway,
)
from pitch_booking.infrastructure.http_payment_gateway import HttpPaymentGateway
from pitch_booking.infrastructure.retrying_payment_gateway import RetryingPaymentGateway

APPROVED = {"entry_id": "PAY-1", "type": "PAYMENT", "amount_kurus": 100, "reference": "r"}
UNAVAILABLE = PaymentUnavailableError("down")
DECLINED = PaymentDeclinedError("declined")


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class ScriptedGateway(PaymentGateway):
    def __init__(self, *outcomes, fake_time: FakeTime | None = None, duration: float = 0.0) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0
        self._time = fake_time
        self._duration = duration

    def refund(self, user_id, amount, reference):
        return self.pay(user_id, amount, reference)

    def pay(self, user_id, amount, reference):
        self.calls += 1
        if self._time:
            self._time.now += self._duration
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def fake_time() -> FakeTime:
    return FakeTime()


def charge(gateway: PaymentGateway) -> str:
    return gateway.pay(UserId("user-1"), Decimal("1"), "reservation-1")


def refund(gateway: PaymentGateway) -> str:
    return gateway.refund(UserId("user-1"), Decimal("1"), "reservation-1")


def retrying(inner, fake_time, **kwargs) -> RetryingPaymentGateway:
    return RetryingPaymentGateway(inner, sleep=fake_time.sleep, monotonic=fake_time.monotonic, **kwargs)


def breaker(inner, fake_time) -> CircuitBreakerPaymentGateway:
    return CircuitBreakerPaymentGateway(inner, monotonic=fake_time.monotonic)


def http_gateway(handler) -> HttpPaymentGateway:
    return HttpPaymentGateway(httpx.Client(base_url="http://payments", transport=httpx.MockTransport(handler)))


def respond(status, body):
    return lambda request: httpx.Response(status, json=body)


def fail_with(error):
    def handler(request):
        raise error

    return handler


@pytest.mark.parametrize(
    "handler",
    [
        respond(503, {"detail": "down", "code": "UNAVAILABLE"}),
        respond(500, {"detail": "boom"}),
        fail_with(httpx.ReadTimeout("timed out")),
        fail_with(httpx.ConnectError("refused")),
    ],
)
def test_http_gateway_maps_transient_failures_to_unavailable(handler):
    with pytest.raises(PaymentUnavailableError, match="temporarily unavailable"):
        charge(http_gateway(handler))


@pytest.mark.parametrize("status", [402, 422, 409])
def test_http_gateway_maps_client_errors_to_declined(status):
    with pytest.raises(PaymentDeclinedError):
        charge(http_gateway(respond(status, {"detail": "no", "code": "X"})))


def test_http_gateway_makes_exactly_one_attempt_with_one_second_timeout():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(201, json=APPROVED)

    assert charge(http_gateway(handler)) == "PAY-1"
    assert len(seen) == 1
    assert seen[0].headers["Idempotency-Key"] == "reservation-1"
    assert HttpPaymentGateway.for_url("http://x")._client.timeout.read == 1.0


def test_retry_recovers_from_transient_failures_with_exponential_backoff(fake_time):
    inner = ScriptedGateway(UNAVAILABLE, UNAVAILABLE, "PAY-1")
    assert charge(retrying(inner, fake_time)) == "PAY-1"
    assert inner.calls == 3
    assert fake_time.sleeps == [0.2, 0.4]


def test_retry_never_retries_a_decline(fake_time):
    inner = ScriptedGateway(DECLINED)
    with pytest.raises(PaymentDeclinedError):
        charge(retrying(inner, fake_time))
    assert inner.calls == 1
    assert fake_time.sleeps == []


def test_retry_gives_up_after_max_attempts(fake_time):
    inner = ScriptedGateway(UNAVAILABLE)
    with pytest.raises(PaymentUnavailableError):
        charge(retrying(inner, fake_time))
    assert inner.calls == 3


def test_retry_stops_when_the_next_attempt_would_exceed_the_budget(fake_time):
    inner = ScriptedGateway(UNAVAILABLE, fake_time=fake_time, duration=1.0)
    with pytest.raises(PaymentUnavailableError):
        charge(retrying(inner, fake_time, budget_seconds=3.0, attempt_timeout_seconds=1.0))
    assert inner.calls == 2
    assert fake_time.sleeps == [0.2]
    assert fake_time.now <= 3.0


def test_breaker_opens_after_three_failed_calls_and_fails_fast(fake_time):
    inner = ScriptedGateway(UNAVAILABLE)
    gateway = breaker(inner, fake_time)
    for _ in range(3):
        with pytest.raises(PaymentUnavailableError):
            charge(gateway)
    assert gateway.state is BreakerState.OPEN
    with pytest.raises(PaymentUnavailableError, match="temporarily unavailable"):
        charge(gateway)
    assert inner.calls == 3


def test_breaker_half_opens_after_cooldown_and_closes_on_success(fake_time):
    inner = ScriptedGateway(UNAVAILABLE)
    gateway = breaker(inner, fake_time)
    for _ in range(3):
        with pytest.raises(PaymentUnavailableError):
            charge(gateway)
    fake_time.now += 29.9
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    assert inner.calls == 3
    fake_time.now += 0.1
    inner.outcomes = ["PAY-1"]
    assert charge(gateway) == "PAY-1"
    assert gateway.state is BreakerState.CLOSED


def test_breaker_reopens_when_the_trial_call_fails(fake_time):
    inner = ScriptedGateway(UNAVAILABLE)
    gateway = breaker(inner, fake_time)
    for _ in range(3):
        with pytest.raises(PaymentUnavailableError):
            charge(gateway)
    fake_time.now += 30
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    assert inner.calls == 4
    assert gateway.state is BreakerState.OPEN
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    assert inner.calls == 4


def test_breaker_counts_a_decline_as_a_healthy_answer(fake_time):
    inner = ScriptedGateway(UNAVAILABLE, UNAVAILABLE, DECLINED, UNAVAILABLE)
    gateway = breaker(inner, fake_time)
    for _ in range(4):
        with pytest.raises((PaymentUnavailableError, PaymentDeclinedError)):
            charge(gateway)
    assert gateway.state is BreakerState.CLOSED


def test_composition_retries_transient_errors_with_the_same_idempotency_key(fake_time):
    seen = []

    def handler(request):
        seen.append(request.headers["Idempotency-Key"])
        if len(seen) < 3:
            raise httpx.ConnectError("refused")
        return httpx.Response(201, json=APPROVED)

    gateway = breaker(retrying(http_gateway(handler), fake_time), fake_time)
    assert charge(gateway) == "PAY-1"
    assert seen == ["reservation-1"] * 3


def test_worst_case_latency_with_a_hanging_service_stays_within_three_seconds(fake_time):
    def hang(request):
        fake_time.now += HttpPaymentGateway.ATTEMPT_TIMEOUT_SECONDS
        raise httpx.ReadTimeout("timed out")

    gateway = breaker(retrying(http_gateway(hang), fake_time), fake_time)
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    assert fake_time.now <= 3.0


def test_open_breaker_answers_without_waiting(fake_time):
    gateway = breaker(retrying(http_gateway(fail_with(httpx.ConnectError("refused"))), fake_time), fake_time)
    for _ in range(3):
        with pytest.raises(PaymentUnavailableError):
            charge(gateway)
    before = fake_time.now
    with pytest.raises(PaymentUnavailableError):
        charge(gateway)
    assert fake_time.now == before


def test_bootstrap_composes_breaker_around_retry_around_http():
    gateway = resilient_payment_gateway("http://payments")
    assert isinstance(gateway, CircuitBreakerPaymentGateway)
    assert isinstance(gateway._inner, RetryingPaymentGateway)
    assert isinstance(gateway._inner._inner, HttpPaymentGateway)
    assert isinstance(build_container().payment_gateway, CircuitBreakerPaymentGateway)


def test_payment_outage_returns_503_and_keeps_reservation_pending(fake_time):
    down = breaker(retrying(http_gateway(fail_with(httpx.ConnectError("refused"))), fake_time), fake_time)
    client = TestClient(create_app(build_container(seed=True, payment_gateway=down)))
    assert client.get("/pitches").status_code == 200
    assert client.get("/pitches/1/slots", params={"day": "2027-01-04"}).status_code == 200
    created = client.post(
        "/reservations",
        json={"pitch_id": 1, "start": "2027-01-04T20:00:00"},
        headers=bearer("a@b.com"),
    )
    assert created.status_code == 201
    paid = client.post(f"/reservations/{created.json()['id']}/pay", headers=bearer("a@b.com"))
    assert paid.status_code == 503
    assert paid.json()["detail"] == "Payment service is temporarily unavailable, please try again"
    assert client.get(f"/reservations/{created.json()['id']}", headers=bearer("a@b.com")).json()["status"] == "PENDING"


class FlakyGateway(FakePaymentGateway):
    def __init__(self) -> None:
        super().__init__()
        self.outage = True

    def pay(self, user_id, amount, reference):
        if self.outage:
            raise PaymentUnavailableError("down")
        return super().pay(user_id, amount, reference)


def test_user_can_retry_after_outage(clock):
    gateway = FlakyGateway()
    container = build_container(clock=clock, payment_gateway=gateway)
    pitch = container.pitch_service.register_pitch("Arena", owner_id=OWNER.user_id, hourly_price=Decimal("1000"))
    r = container.reservation_service.create_reservation(pitch.id, ALI, at(MONDAY, 20))
    with pytest.raises(PaymentUnavailableError):
        container.reservation_service.pay(r.id, ALI.user_id)
    assert r.status is ReservationStatus.PENDING
    gateway.outage = False
    container.reservation_service.pay(r.id, ALI.user_id)
    assert r.status is ReservationStatus.CONFIRMED
    assert len(gateway.charges) == 1


def test_insufficient_balance_maps_to_a_domain_error_and_is_never_retried(fake_time):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(402, json={"detail": "x", "code": "INSUFFICIENT_BALANCE", "balance_kurus": 100000, "required_kurus": 156000})

    gateway = breaker(retrying(http_gateway(handler), fake_time), fake_time)
    with pytest.raises(InsufficientBalanceError) as raised:
        charge(gateway)
    assert (raised.value.balance, raised.value.required) == (Decimal("1000.00"), Decimal("1560.00"))
    assert len(seen) == 1
    assert gateway.state is BreakerState.CLOSED


def test_refund_goes_through_the_same_retry_and_breaker(fake_time):
    keys = []

    def handler(request):
        keys.append((request.url.path, request.headers["Idempotency-Key"]))
        if len(keys) < 2:
            raise httpx.ConnectError("refused")
        return httpx.Response(201, json=APPROVED)

    assert refund(breaker(retrying(http_gateway(handler), fake_time), fake_time)) == "PAY-1"
    assert keys == [("/v1/refunds", "refund-reservation-1")] * 2


def test_open_breaker_also_blocks_refunds(fake_time):
    inner = ScriptedGateway(UNAVAILABLE)
    gateway = breaker(inner, fake_time)
    for _ in range(3):
        with pytest.raises(PaymentUnavailableError):
            charge(gateway)
    with pytest.raises(PaymentUnavailableError):
        refund(gateway)
    assert inner.calls == 3
