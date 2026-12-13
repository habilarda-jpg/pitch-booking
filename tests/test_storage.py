import threading
from contextlib import contextmanager
from decimal import Decimal

import pytest
from fakes import FakePaymentGateway

import payment_service.bootstrap as payment_bootstrap
import pitch_booking.bootstrap as bootstrap
from conftest import ALI, MONDAY, OWNER, at, user
from payment_service.infrastructure.in_memory_store import InMemoryWalletLedger
from pitch_booking.application.event_publisher import EventPublisher
from pitch_booking.application.ports import UnitOfWork
from pitch_booking.application.reservation_service import ReservationService
from pitch_booking.bootstrap import Settings, build_container, storage_for
from pitch_booking.domain.errors import SlotUnavailableError
from pitch_booking.domain.factories import ReservationFactory
from pitch_booking.domain.pricing import PriceCalculator
from pitch_booking.infrastructure.in_memory_repositories import (
    InMemoryPitchRepository,
    InMemoryReservationRepository,
)
from pitch_booking.infrastructure.in_memory_unit_of_work import InMemoryUnitOfWork
from pitch_booking.infrastructure.postgres_repositories import (
    PostgresPitchRepository,
    PostgresReservationRepository,
    PostgresUnitOfWork,
)


class RecordingUnitOfWork(UnitOfWork):
    def __init__(self) -> None:
        self.locked: list[int] = []
        self.active = False

    @contextmanager
    def locking_pitch(self, pitch_id):
        self.locked.append(pitch_id)
        self.active = True
        try:
            yield
        finally:
            self.active = False


class CheckingReservationRepository(InMemoryReservationRepository):
    def __init__(self, unit_of_work: RecordingUnitOfWork) -> None:
        super().__init__()
        self._unit_of_work = unit_of_work
        self.calls_inside: list[str] = []

    def list_for_pitch(self, pitch_id):
        self.calls_inside.append(f"list:{self._unit_of_work.active}")
        return super().list_for_pitch(pitch_id)

    def save(self, reservation):
        self.calls_inside.append(f"save:{self._unit_of_work.active}")
        super().save(reservation)


def service(pitches, reservations, unit_of_work, clock):
    return ReservationService(
        pitches,
        reservations,
        ReservationFactory(PriceCalculator()),
        FakePaymentGateway(),
        EventPublisher(),
        clock,
        unit_of_work,
    )


def test_overlap_check_and_insert_run_inside_one_pitch_transaction(clock):
    unit_of_work = RecordingUnitOfWork()
    pitches = InMemoryPitchRepository()
    reservations = CheckingReservationRepository(unit_of_work)
    container = build_container(clock=clock, payment_gateway=FakePaymentGateway())
    pitch = container.pitch_service.register_pitch("A", OWNER.user_id, Decimal("1000"))
    pitches.save(pitch)
    service(pitches, reservations, unit_of_work, clock).create_reservation(pitch.id, ALI, at(MONDAY, 20))
    assert unit_of_work.locked == [pitch.id]
    assert reservations.calls_inside == ["list:True", "save:True"]


def test_concurrent_bookings_of_the_same_hour_produce_exactly_one_reservation(container, pitch):
    players = [user(f"player{i}@example.com") for i in range(12)]
    barrier = threading.Barrier(len(players))
    outcomes: list[str] = []

    def attempt(player):
        barrier.wait()
        try:
            container.reservation_service.create_reservation(pitch.id, player, at(MONDAY, 20))
            outcomes.append("booked")
        except SlotUnavailableError:
            outcomes.append("taken")

    threads = [threading.Thread(target=attempt, args=(p,)) for p in players]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["booked"] + ["taken"] * (len(players) - 1)


def test_in_memory_unit_of_work_serialises_per_pitch_only():
    unit_of_work = InMemoryUnitOfWork()
    with unit_of_work.locking_pitch(1):
        other = threading.Thread(target=lambda: unit_of_work.locking_pitch(2).__enter__())
        other.start()
        other.join(timeout=1)
        assert not other.is_alive()


def test_no_database_url_means_in_memory_storage():
    storage = storage_for(Settings())
    assert isinstance(storage.pitches, InMemoryPitchRepository)
    assert isinstance(storage.unit_of_work, InMemoryUnitOfWork)
    assert not storage.persistent


def test_database_url_selects_the_postgres_adapters(monkeypatch):
    opened = []

    class FakeDatabase:
        def __init__(self, url):
            opened.append(url)

    monkeypatch.setattr(bootstrap, "PostgresDatabase", FakeDatabase)
    storage = storage_for(Settings(database_url="postgresql://example/db"))
    assert opened == ["postgresql://example/db"]
    assert isinstance(storage.pitches, PostgresPitchRepository)
    assert isinstance(storage.reservations, PostgresReservationRepository)
    assert isinstance(storage.unit_of_work, PostgresUnitOfWork)
    assert storage.persistent


def test_demo_pitches_are_only_seeded_into_memory():
    persistent = bootstrap.Storage(
        InMemoryPitchRepository(), InMemoryReservationRepository(), InMemoryUnitOfWork(), persistent=True
    )
    container = build_container(seed=True, payment_gateway=FakePaymentGateway(), storage=persistent)
    assert container.pitch_service.list_pitches() == []
    assert len(build_container(seed=True, payment_gateway=FakePaymentGateway()).pitch_service.list_pitches()) == 2


def test_payment_store_defaults_to_memory_and_postgres_with_a_url(monkeypatch):
    storage = payment_bootstrap.storage_for(payment_bootstrap.PaymentSettings())
    assert isinstance(storage.ledger, InMemoryWalletLedger)
    assert not storage.persistent
    monkeypatch.setattr(payment_bootstrap, "PaymentDatabase", lambda url: f"db:{url}")
    storage = payment_bootstrap.storage_for(payment_bootstrap.PaymentSettings(database_url="postgresql://p"))
    assert isinstance(storage.ledger, payment_bootstrap.PostgresWalletLedger)
    assert storage.persistent
