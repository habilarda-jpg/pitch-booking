import os
import threading
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
from fakes import FakePaymentGateway
from fastapi.testclient import TestClient

from conftest import ALI, MONDAY, NOW, OWNER, VELI, at, bearer, user
from payment_service.app import create_app as create_payment_app
from payment_service.domain.payment import Payment, PaymentStatus
from payment_service.infrastructure.fault_injection import FaultInjector, FaultSettings
from payment_service.infrastructure.postgres_store import PostgresPaymentStore
from pitch_booking.api.app import create_app
from pitch_booking.bootstrap import Settings, build_container
from pitch_booking.domain.errors import NotFoundError, SlotUnavailableError
from pitch_booking.domain.reservation import PENDING_HOLD, Reservation, ReservationStatus
from pitch_booking.infrastructure.clock import FixedClock

DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")
MIGRATIONS = Path(__file__).resolve().parent.parent / "db" / "migrations"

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
        conn.execute("truncate booking.reservations, booking.pitches restart identity cascade")
        conn.execute("truncate payment.payments")


@pytest.fixture
def pg_container(clock):
    container = build_container(
        clock=clock, payment_gateway=FakePaymentGateway(), settings=Settings(database_url=DATABASE_URL)
    )
    yield container
    container.storage.pitches._db.close()


@pytest.fixture
def pg_pitch(pg_container):
    return pg_container.pitch_service.register_pitch("Arena", OWNER.user_id, Decimal("1000"))


def test_pitches_round_trip(pg_container, pg_pitch):
    service = pg_container.pitch_service
    assert service.get_pitch(pg_pitch.id) == pg_pitch
    service.change_price(pg_pitch.id, OWNER.user_id, Decimal("1250.50"))
    assert service.get_pitch(pg_pitch.id).hourly_price == Decimal("1250.50")
    assert [p.id for p in service.list_owned_by(OWNER.user_id)] == [pg_pitch.id]
    assert service.list_owned_by(VELI.user_id) == []
    with pytest.raises(NotFoundError):
        service.get_pitch(999)


def test_reservation_lifecycle_is_persisted(pg_container, pg_pitch, clock):
    service = pg_container.reservation_service
    created = service.create_reservation(pg_pitch.id, ALI, at(MONDAY, 20), hours=2)
    loaded = service.get_reservation(created.id, ALI.user_id)
    assert (loaded.id, loaded.pitch_id, loaded.customer_id, loaded.customer_email) == (
        created.id,
        pg_pitch.id,
        ALI.user_id,
        ALI.email,
    )
    assert (loaded.start, loaded.end, loaded.hours) == (at(MONDAY, 20), at(MONDAY, 22), 2)
    assert loaded.status is ReservationStatus.PENDING
    assert loaded.created_at == NOW
    assert loaded.expires_at == NOW + PENDING_HOLD
    assert loaded.price == Decimal("2600.00")
    service.pay(created.id, ALI.user_id, "4242424242424242")
    confirmed = service.get_reservation(created.id, ALI.user_id)
    assert confirmed.status is ReservationStatus.CONFIRMED
    assert confirmed.payment_reference == "PAY-1000"
    assert [r.id for r in service.list_for_customer(ALI.user_id)] == [created.id]
    with pytest.raises(NotFoundError):
        service.get_reservation(created.id, VELI.user_id)


def test_lazy_expiry_is_written_back_and_frees_the_slot(pg_container, pg_pitch, clock):
    service = pg_container.reservation_service
    hold = service.create_reservation(pg_pitch.id, ALI, at(MONDAY, 20))
    with pytest.raises(SlotUnavailableError):
        service.create_reservation(pg_pitch.id, VELI, at(MONDAY, 20))
    clock.advance(PENDING_HOLD)
    again = service.create_reservation(pg_pitch.id, VELI, at(MONDAY, 20))
    assert service.get_reservation(hold.id, ALI.user_id).status is ReservationStatus.EXPIRED
    assert again.status is ReservationStatus.PENDING


def test_concurrent_bookings_cannot_double_book(pg_pitch, clock):
    containers = [
        build_container(clock=FixedClock(NOW), payment_gateway=FakePaymentGateway(), settings=Settings(database_url=DATABASE_URL))
        for _ in range(2)
    ]
    players = [user(f"player{i}@example.com") for i in range(8)]
    barrier = threading.Barrier(len(players))
    outcomes: list[str] = []

    def attempt(index, player):
        barrier.wait()
        try:
            containers[index % 2].reservation_service.create_reservation(pg_pitch.id, player, at(MONDAY, 20), hours=2)
            outcomes.append("booked")
        except SlotUnavailableError:
            outcomes.append("taken")

    threads = [threading.Thread(target=attempt, args=(i, p)) for i, p in enumerate(players)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    for container in containers:
        container.storage.pitches._db.close()
    assert sorted(outcomes) == ["booked"] + ["taken"] * (len(players) - 1)


def test_database_constraint_rejects_overlap_even_without_the_use_case(pg_container, pg_pitch):
    repository = pg_container.storage.reservations
    first = pg_container.reservation_service.create_reservation(pg_pitch.id, ALI, at(MONDAY, 20))
    clash = Reservation(
        id=repository.next_id(),
        pitch_id=pg_pitch.id,
        customer_id=VELI.user_id,
        customer_email=VELI.email,
        start=at(MONDAY, 19),
        hours=2,
        price=Decimal("2000"),
        created_at=NOW,
    )
    with pytest.raises(SlotUnavailableError):
        repository.save(clash)
    first.cancel()
    repository.save(first)
    repository.save(clash)
    assert repository.get(clash.id).start == at(MONDAY, 19)


def test_api_flow_against_postgres(clock):
    container = build_container(clock=clock, payment_gateway=FakePaymentGateway(), settings=Settings(database_url=DATABASE_URL))
    client = TestClient(create_app(container))
    owner = bearer("owner@example.com")
    pitch = client.post("/pitches", json={"name": "Saha", "hourly_price": "1000"}, headers=owner).json()
    created = client.post("/reservations", json={"pitch_id": pitch["id"], "start": "2026-11-02T20:00:00"}, headers=bearer("a@b.com"))
    assert created.status_code == 201
    assert client.get("/me/reservations", headers=bearer("a@b.com")).json()[0]["id"] == created.json()["id"]
    assert client.patch(f"/pitches/{pitch['id']}/price", json={"hourly_price": "1"}, headers=bearer("a@b.com")).status_code == 403
    clock.advance(timedelta(minutes=15))
    paid = client.post(f"/reservations/{created.json()['id']}/pay", json={"card_number": "4242424242424242"}, headers=bearer("a@b.com"))
    assert paid.status_code == 409
    container.storage.pitches._db.close()


def test_payment_store_round_trip_and_idempotency():
    store = PostgresPaymentStore(DATABASE_URL)
    client = TestClient(create_payment_app(store=store, faults=FaultInjector(FaultSettings())))
    body = {"amount_kurus": 156000, "card_number": "4242424242424242", "reference": "reservation-1"}
    first = client.post("/v1/payments", json=body, headers={"Idempotency-Key": "reservation-1"})
    second = client.post("/v1/payments", json=body, headers={"Idempotency-Key": "reservation-1"})
    assert first.status_code == second.status_code == 201
    assert second.headers["Idempotent-Replayed"] == "true"
    assert first.json() == second.json()
    assert client.get(f"/v1/payments/{first.json()['payment_id']}").json() == first.json()
    [stored] = store.all()
    assert stored == Payment(
        payment_id=first.json()["payment_id"],
        idempotency_key="reservation-1",
        request_fingerprint=stored.request_fingerprint,
        amount_kurus=156000,
        reference="reservation-1",
        card_last4="4242",
        status=PaymentStatus.APPROVED,
    )
    store.close()


def test_row_level_security_is_enabled_on_every_table():
    with psycopg.connect(DATABASE_URL) as conn:
        rows = conn.execute(
            "select n.nspname, c.relname, c.relrowsecurity from pg_class c "
            "join pg_namespace n on n.oid = c.relnamespace "
            "where n.nspname in ('booking', 'payment') and c.relkind = 'r'"
        ).fetchall()
        policies = conn.execute(
            "select count(*) from pg_policies where schemaname in ('booking', 'payment')"
        ).fetchone()
    assert {(schema, table) for schema, table, _ in rows} == {
        ("booking", "pitches"),
        ("booking", "reservations"),
        ("payment", "payments"),
    }
    assert all(enabled for _, _, enabled in rows)
    assert policies == (0,)
