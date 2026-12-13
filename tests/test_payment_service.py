import random
import threading

import pytest
from payment_support import (
    DECLINED_CARD,
    GOOD_CARD,
    INTERNAL,
    add_card,
    auth,
    internal,
    payment_client,
    payment_container,
    top_up,
)

from payment_service.domain.wallet import MAX_TOP_UP_KURUS, MIN_TOP_UP_KURUS
from payment_service.infrastructure.dev_token_verifier import dev_user_id
from payment_service.infrastructure.fault_injection import FaultInjector, FaultSettings

ALI = str(dev_user_id("ali@example.com"))


@pytest.fixture
def container():
    return payment_container()


@pytest.fixture
def client(container):
    return payment_client(container)


@pytest.fixture
def card(client):
    return add_card(client).json()


def balance(client, email="ali@example.com"):
    return client.get("/v1/wallet", headers=auth(email)).json()["balance_kurus"]


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_saved_card_is_masked_and_the_number_is_never_stored_or_returned(client, container):
    response = add_card(client)
    assert response.status_code == 201
    body = response.json()
    assert body == {
        "card_id": body["card_id"],
        "brand": "VISA",
        "last4": "4242",
        "masked": "•••• 4242",
        "expiry_month": 12,
        "expiry_year": 2030,
    }
    [stored] = container.storage.cards.all()
    assert "4242424242424242" not in repr(stored)
    assert stored.token.startswith("tok_") and "4242" not in stored.token
    assert "4242424242424242" not in client.get("/v1/cards", headers=auth("ali@example.com")).text


@pytest.mark.parametrize(
    "overrides",
    [{"number": "4242 4242 4242"}, {"number": "4242x42424242424"}, {"expiry_month": 13}, {"holder_name": ""}],
)
def test_invalid_card_input_is_rejected_without_echoing_the_number(client, overrides):
    response = add_card(client, **overrides)
    assert response.status_code == 422
    assert "4242" not in response.text


def test_expired_card_is_rejected(client):
    response = add_card(client, expiry_month=10, expiry_year=2026)
    assert response.status_code == 422
    assert response.json() == {"detail": "This card has expired", "code": "INVALID_CARD"}


def test_users_only_see_and_use_their_own_cards(client, card):
    assert [c["card_id"] for c in client.get("/v1/cards", headers=auth("ali@example.com")).json()] == [card["card_id"]]
    assert client.get("/v1/cards", headers=auth("veli@example.com")).json() == []
    assert client.delete(f"/v1/cards/{card['card_id']}", headers=auth("veli@example.com")).status_code == 404
    assert top_up(client, card["card_id"], 50000, email="veli@example.com").status_code == 404
    assert client.delete(f"/v1/cards/{card['card_id']}", headers=auth("ali@example.com")).status_code == 204
    assert client.get("/v1/cards", headers=auth("ali@example.com")).json() == []


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", "/v1/cards"), ("post", "/v1/cards"), ("delete", "/v1/cards/x"), ("get", "/v1/wallet"), ("post", "/v1/wallet/top-ups")],
)
def test_card_and_wallet_endpoints_need_a_user_token(client, method, path):
    assert client.request(method, path, headers={"Idempotency-Key": "k"}).status_code == 401
    assert client.request(method, path, headers={"Authorization": "Bearer nope", "Idempotency-Key": "k"}).status_code == 401


def test_top_up_charges_the_saved_card_and_adds_a_ledger_entry(client, card):
    response = top_up(client, card["card_id"], 150000)
    assert response.status_code == 201
    assert response.json()["type"] == "TOP_UP"
    assert response.json()["balance_kurus"] == 150000
    wallet = client.get("/v1/wallet", headers=auth("ali@example.com")).json()
    assert wallet["balance_kurus"] == 150000
    assert [(e["type"], e["signed_amount_kurus"]) for e in wallet["entries"]] == [("TOP_UP", 150000)]


def test_declined_card_cannot_top_up(client):
    declined = add_card(client, number=DECLINED_CARD).json()
    response = top_up(client, declined["card_id"], 50000)
    assert response.status_code == 402
    assert response.json() == {"detail": "Insufficient funds", "code": "DECLINED"}
    assert balance(client) == 0
    assert top_up(client, declined["card_id"], 50000).status_code == 402


def test_top_up_is_idempotent(client, card):
    first = top_up(client, card["card_id"], 50000, key="k-1")
    second = top_up(client, card["card_id"], 50000, key="k-1")
    assert second.status_code == 201
    assert second.headers["Idempotent-Replayed"] == "true"
    assert second.json()["entry_id"] == first.json()["entry_id"]
    assert balance(client) == 50000
    assert top_up(client, card["card_id"], 60000, key="k-1").status_code == 409


@pytest.mark.parametrize("amount", [MIN_TOP_UP_KURUS - 1, MAX_TOP_UP_KURUS + 1])
def test_top_up_limits(client, card, amount):
    response = top_up(client, card["card_id"], amount)
    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_AMOUNT"


def test_internal_endpoints_need_the_service_token(client):
    body = {"user_id": ALI, "amount_kurus": 100, "reference": "reservation-1"}
    for path in ("/v1/payments", "/v1/refunds"):
        assert client.post(path, json=body, headers={"Idempotency-Key": "k"}).status_code == 401
        assert client.post(path, json=body, headers={"Idempotency-Key": "k", "X-Internal-Token": "wrong"}).status_code == 401
        assert client.post(path, json=body, headers={"Idempotency-Key": "k", **auth("ali@example.com")}).status_code == 401
    assert client.get("/v1/payments/TXN-1000").status_code == 401


def test_payment_debits_the_wallet(client, card):
    top_up(client, card["card_id"], 200000)
    response = internal(client, "/v1/payments", ALI, 156000)
    assert response.status_code == 201
    body = response.json()
    assert (body["type"], body["amount_kurus"], body["reference"], body["balance_kurus"]) == ("PAYMENT", 156000, "reservation-1", 44000)
    assert client.get(f"/v1/payments/{body['entry_id']}", headers=INTERNAL).json()["signed_amount_kurus"] == -156000


def test_insufficient_balance_is_402_with_both_amounts(client, card):
    top_up(client, card["card_id"], 100000)
    response = internal(client, "/v1/payments", ALI, 156000)
    assert response.status_code == 402
    assert response.json() == {
        "detail": "Insufficient balance: the wallet holds 100000 kuruş but 156000 kuruş are required",
        "code": "INSUFFICIENT_BALANCE",
        "balance_kurus": 100000,
        "required_kurus": 156000,
    }
    assert balance(client) == 100000


def test_the_same_payment_key_never_debits_twice(client, card):
    top_up(client, card["card_id"], 400000)
    first = internal(client, "/v1/payments", ALI, 156000)
    second = internal(client, "/v1/payments", ALI, 156000)
    assert second.status_code == 201
    assert second.headers["Idempotent-Replayed"] == "true"
    assert second.json()["entry_id"] == first.json()["entry_id"]
    assert balance(client) == 244000
    assert internal(client, "/v1/payments", ALI, 1000).status_code == 409


def test_insufficient_attempt_does_not_bind_the_key(client, card):
    assert internal(client, "/v1/payments", ALI, 156000).status_code == 402
    top_up(client, card["card_id"], 200000)
    assert internal(client, "/v1/payments", ALI, 156000).status_code == 201


def test_concurrent_debits_never_drive_the_balance_negative(container, client, card):
    top_up(client, card["card_id"], 100000)
    barrier = threading.Barrier(10)
    outcomes = []

    def pay(i):
        barrier.wait()
        try:
            container.wallet.pay(ALI, 30000, f"reservation-{i}", f"reservation-{i}")
            outcomes.append("paid")
        except Exception as exc:
            outcomes.append(type(exc).__name__)

    threads = [threading.Thread(target=pay, args=(i,)) for i in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["InsufficientBalanceError"] * 7 + ["paid"] * 3
    assert balance(client) == 10000


def test_refund_returns_the_payment_to_the_wallet_once(client, card):
    top_up(client, card["card_id"], 200000)
    internal(client, "/v1/payments", ALI, 156000)
    refund = internal(client, "/v1/refunds", ALI, 156000, key="refund-reservation-1")
    assert refund.status_code == 201
    assert refund.json()["type"] == "REFUND"
    assert balance(client) == 200000
    replay = internal(client, "/v1/refunds", ALI, 156000, key="refund-reservation-1")
    assert replay.headers["Idempotent-Replayed"] == "true"
    again = internal(client, "/v1/refunds", ALI, 156000, key="refund-again")
    assert again.status_code == 409
    assert again.json()["code"] == "NOTHING_TO_REFUND"
    assert internal(client, "/v1/refunds", ALI, 100, reference="reservation-9", key="r9").status_code == 409
    assert balance(client) == 200000


def test_ledger_sum_always_equals_the_balance(container, client, card):
    rng = random.Random(7)
    top_up(client, card["card_id"], 2_000_000, key="seed")
    for i in range(40):
        amount = rng.randint(1, 300_000)
        kind = rng.choice(["pay", "top-up", "refund"])
        if kind == "pay":
            internal(client, "/v1/payments", ALI, amount, reference=f"r-{i}")
        elif kind == "top-up":
            top_up(client, card["card_id"], max(amount, 1000), key=f"t-{i}")
        else:
            internal(client, "/v1/refunds", ALI, amount, reference=f"r-{i - 1}", key=f"refund-{i}")
    entries = container.storage.ledger.all()
    assert sum(e.signed_amount for e in entries) == balance(client) >= 0
    wallet = client.get("/v1/wallet", headers=auth("ali@example.com")).json()
    assert len(wallet["entries"]) == 20


def test_fault_injection_hits_internal_calls_only():
    sleeps = []
    faults = FaultInjector(FaultSettings(failure_rate=1.0, latency_ms=250), rng=lambda: 0.5, sleep=sleeps.append)
    client = payment_client(payment_container(faults=faults))
    response = internal(client, "/v1/payments", ALI, 100)
    assert response.status_code == 503
    assert response.json()["code"] == "UNAVAILABLE"
    assert sleeps == [0.25]
    assert client.get("/v1/wallet", headers=auth("ali@example.com")).status_code == 200
    assert client.get("/health").status_code == 200


def test_fault_settings_from_env(monkeypatch):
    monkeypatch.setenv("PAYMENT_FAILURE_RATE", "0.3")
    monkeypatch.setenv("PAYMENT_LATENCY_MS", "1500")
    assert FaultSettings.from_env() == FaultSettings(failure_rate=0.3, latency_ms=1500)
    monkeypatch.delenv("PAYMENT_FAILURE_RATE")
    monkeypatch.delenv("PAYMENT_LATENCY_MS")
    assert FaultSettings.from_env() == FaultSettings()


def test_cors_allows_the_frontend_to_call_the_wallet(client):
    preflight = client.options(
        "/v1/wallet/top-ups",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
        },
    )
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "evil" not in client.get("/health", headers={"Origin": "http://evil.example"}).headers.get("access-control-allow-origin", "")
