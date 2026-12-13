import pytest
from fastapi.testclient import TestClient

from payment_service.app import create_app
from payment_service.infrastructure.fault_injection import (
    FaultInjector,
    FaultSettings,
)
from payment_service.infrastructure.in_memory_store import InMemoryPaymentStore

GOOD_CARD = "4242424242424242"
DECLINED_CARD = "4000000000000002"


@pytest.fixture
def store() -> InMemoryPaymentStore:
    return InMemoryPaymentStore()


@pytest.fixture
def client(store) -> TestClient:
    return TestClient(create_app(store=store, faults=FaultInjector(FaultSettings())))


def pay(client, key="reservation-1", **overrides):
    body = {"amount_kurus": 156000, "card_number": GOOD_CARD, "reference": "reservation-1", **overrides}
    return client.post("/v1/payments", json=body, headers={"Idempotency-Key": key})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_approved_payment_returns_201_and_can_be_read_back(client):
    response = pay(client)
    assert response.status_code == 201
    body = response.json()
    assert body == {
        "payment_id": body["payment_id"],
        "status": "APPROVED",
        "amount_kurus": 156000,
        "reference": "reservation-1",
    }
    assert client.get(f"/v1/payments/{body['payment_id']}").json() == body


def test_declined_card_returns_402_with_code(client, store):
    response = pay(client, card_number=DECLINED_CARD)
    assert response.status_code == 402
    assert response.json() == {"detail": "Insufficient funds", "code": "DECLINED"}
    assert store.all() == []


@pytest.mark.parametrize(
    "overrides",
    [{"amount_kurus": 0}, {"card_number": "1234"}, {"reference": ""}, {"amount_kurus": "abc"}],
)
def test_invalid_input_returns_422(client, overrides):
    assert pay(client, **overrides).status_code == 422


def test_missing_idempotency_key_returns_422(client):
    body = {"amount_kurus": 100, "card_number": GOOD_CARD, "reference": "r"}
    assert client.post("/v1/payments", json=body).status_code == 422


def test_same_key_and_body_returns_original_result_without_charging_twice(client, store):
    first = pay(client)
    second = pay(client)
    assert second.status_code == 201
    assert second.json() == first.json()
    assert second.headers["Idempotent-Replayed"] == "true"
    assert len(store.all()) == 1


def test_same_key_with_different_body_returns_409(client, store):
    pay(client)
    conflict = pay(client, amount_kurus=1)
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IDEMPOTENCY_CONFLICT"
    assert len(store.all()) == 1


def test_declined_attempt_does_not_bind_the_key(client):
    assert pay(client, card_number=DECLINED_CARD).status_code == 402
    assert pay(client).status_code == 201


def test_unknown_payment_returns_404(client):
    assert client.get("/v1/payments/PAY-404").status_code == 404


def test_card_number_is_not_stored(client, store):
    pay(client)
    stored = store.all()[0]
    assert stored.card_last4 == "4242"
    assert GOOD_CARD not in repr(stored)


def test_fault_injection_returns_503_and_does_not_charge(store):
    sleeps = []
    faults = FaultInjector(FaultSettings(failure_rate=1.0, latency_ms=250), rng=lambda: 0.5, sleep=sleeps.append)
    client = TestClient(create_app(store=store, faults=faults))
    response = pay(client)
    assert response.status_code == 503
    assert response.json()["code"] == "UNAVAILABLE"
    assert sleeps == [0.25]
    assert store.all() == []
    assert client.get("/health").status_code == 200


def test_fault_settings_from_env(monkeypatch):
    monkeypatch.setenv("PAYMENT_FAILURE_RATE", "0.3")
    monkeypatch.setenv("PAYMENT_LATENCY_MS", "1500")
    assert FaultSettings.from_env() == FaultSettings(failure_rate=0.3, latency_ms=1500)
    monkeypatch.delenv("PAYMENT_FAILURE_RATE")
    monkeypatch.delenv("PAYMENT_LATENCY_MS")
    assert FaultSettings.from_env() == FaultSettings()
