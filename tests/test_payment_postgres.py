import os
import threading
from pathlib import Path

import psycopg
import pytest
from payment_support import GOOD_CARD, add_card, auth, internal, payment_client, payment_container, top_up

from payment_service.bootstrap import PaymentSettings, storage_for
from payment_service.domain.errors import InsufficientBalanceError
from payment_service.infrastructure.dev_token_verifier import dev_user_id

DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")
MIGRATIONS = Path(__file__).resolve().parent.parent / "db" / "migrations"
ALI = str(dev_user_id("ali@example.com"))

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(not DATABASE_URL, reason="set TEST_DATABASE_URL to run Postgres integration tests"),
]


@pytest.fixture(scope="module", autouse=True)
def schema():
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            conn.execute(migration.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def clean_tables():
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        conn.execute("truncate payment.wallet_entries, payment.wallets, payment.cards")


@pytest.fixture
def container():
    storage = storage_for(PaymentSettings(database_url=DATABASE_URL))
    container = payment_container(settings=PaymentSettings(database_url=DATABASE_URL), storage=storage)
    yield container
    storage.cards._db.close()


@pytest.fixture
def client(container):
    return payment_client(container)


def test_cards_are_stored_without_the_card_number(client):
    card = add_card(client).json()
    with psycopg.connect(DATABASE_URL) as conn:
        row = conn.execute("select * from payment.cards where card_id = %s", (card["card_id"],)).fetchone()
    assert "4242424242424242" not in repr(row)
    assert [c["masked"] for c in client.get("/v1/cards", headers=auth("ali@example.com")).json()] == ["•••• 4242"]
    assert client.delete(f"/v1/cards/{card['card_id']}", headers=auth("veli@example.com")).status_code == 404


def test_ledger_round_trip_and_balance_matches_the_entries(client):
    card = add_card(client, number=GOOD_CARD).json()
    top_up(client, card["card_id"], 200000)
    assert internal(client, "/v1/payments", ALI, 156000).status_code == 201
    assert internal(client, "/v1/payments", ALI, 156000).headers["Idempotent-Replayed"] == "true"
    assert internal(client, "/v1/payments", ALI, 50000, reference="reservation-2").status_code == 402
    assert internal(client, "/v1/refunds", ALI, 156000, key="refund-reservation-1").status_code == 201
    wallet = client.get("/v1/wallet", headers=auth("ali@example.com")).json()
    assert wallet["balance_kurus"] == 200000
    assert [e["type"] for e in wallet["entries"]] == ["REFUND", "PAYMENT", "TOP_UP"]
    with psycopg.connect(DATABASE_URL) as conn:
        total = conn.execute("select sum(case type when 'PAYMENT' then -amount_kurus else amount_kurus end) from payment.wallet_entries").fetchone()[0]
        stored = conn.execute("select balance_kurus from payment.wallets").fetchone()[0]
    assert total == stored == 200000


def test_concurrent_debits_across_two_pools_never_go_negative(client):
    card = add_card(client).json()
    top_up(client, card["card_id"], 100000)
    storages = [storage_for(PaymentSettings(database_url=DATABASE_URL)) for _ in range(2)]
    containers = [payment_container(settings=PaymentSettings(database_url=DATABASE_URL), storage=s) for s in storages]
    barrier = threading.Barrier(8)
    outcomes = []

    def pay(i):
        barrier.wait()
        try:
            containers[i % 2].wallet.pay(ALI, 30000, f"reservation-{i}", f"reservation-{i}")
            outcomes.append("paid")
        except InsufficientBalanceError:
            outcomes.append("insufficient")

    threads = [threading.Thread(target=pay, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    for storage in storages:
        storage.cards._db.close()
    assert sorted(outcomes) == ["insufficient"] * 5 + ["paid"] * 3
    assert client.get("/v1/wallet", headers=auth("ali@example.com")).json()["balance_kurus"] == 10000


def test_ledger_entries_are_immutable_and_balance_cannot_go_negative(client):
    card = add_card(client).json()
    top_up(client, card["card_id"], 10000)
    with psycopg.connect(DATABASE_URL) as conn:
        with pytest.raises(psycopg.errors.RaiseException):
            conn.execute("update payment.wallet_entries set amount_kurus = 1")
        conn.rollback()
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("update payment.wallets set balance_kurus = -1")
