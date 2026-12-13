from collections.abc import Iterator
from contextlib import contextmanager

from psycopg import errors

from pitch_booking.application.ports import PitchRepository, ReservationRepository, UnitOfWork
from pitch_booking.domain.errors import NotFoundError, SlotUnavailableError
from pitch_booking.domain.pitch import Pitch
from pitch_booking.domain.reservation import Reservation, ReservationStatus
from pitch_booking.domain.user import UserId
from pitch_booking.infrastructure.postgres_database import PostgresDatabase, Row

PITCH_COLUMNS = "id, name, owner_id, hourly_price"
RESERVATION_COLUMNS = (
    "id, pitch_id, customer_id, customer_email, start_at, hours, price, status, "
    "payment_reference, created_at"
)


def pitch_from(row: Row) -> Pitch:
    return Pitch(
        id=row["id"],
        name=row["name"],
        owner_id=UserId(str(row["owner_id"])),
        hourly_price=row["hourly_price"],
    )


def reservation_from(row: Row) -> Reservation:
    return Reservation.restore(
        ReservationStatus(row["status"]),
        id=row["id"],
        pitch_id=row["pitch_id"],
        customer_id=UserId(str(row["customer_id"])),
        customer_email=row["customer_email"],
        start=row["start_at"],
        hours=row["hours"],
        price=row["price"],
        created_at=row["created_at"],
        payment_reference=row["payment_reference"],
    )


class PostgresPitchRepository(PitchRepository):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def next_id(self) -> int:
        with self._db.connection() as conn:
            row = conn.execute(
                "select nextval(pg_get_serial_sequence('booking.pitches', 'id')) as id"
            ).fetchone()
        assert row is not None
        return row["id"]

    def save(self, pitch: Pitch) -> None:
        with self._db.connection() as conn:
            conn.execute(
                "insert into booking.pitches (id, name, owner_id, hourly_price) "
                "values (%s, %s, %s, %s) "
                "on conflict (id) do update set name = excluded.name, "
                "hourly_price = excluded.hourly_price",
                (pitch.id, pitch.name, pitch.owner_id, pitch.hourly_price),
            )

    def get(self, pitch_id: int) -> Pitch:
        with self._db.connection() as conn:
            row = conn.execute(
                f"select {PITCH_COLUMNS} from booking.pitches where id = %s", (pitch_id,)
            ).fetchone()
        if row is None:
            raise NotFoundError(f"Pitch {pitch_id} not found")
        return pitch_from(row)

    def list_all(self) -> list[Pitch]:
        with self._db.connection() as conn:
            rows = conn.execute(f"select {PITCH_COLUMNS} from booking.pitches order by id").fetchall()
        return [pitch_from(row) for row in rows]

    def list_for_owner(self, owner_id: UserId) -> list[Pitch]:
        with self._db.connection() as conn:
            rows = conn.execute(
                f"select {PITCH_COLUMNS} from booking.pitches where owner_id = %s order by id",
                (owner_id,),
            ).fetchall()
        return [pitch_from(row) for row in rows]


class PostgresReservationRepository(ReservationRepository):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def next_id(self) -> int:
        with self._db.connection() as conn:
            row = conn.execute(
                "select nextval(pg_get_serial_sequence('booking.reservations', 'id')) as id"
            ).fetchone()
        assert row is not None
        return row["id"]

    def save(self, reservation: Reservation) -> None:
        try:
            with self._db.connection() as conn:
                conn.execute(
                    "insert into booking.reservations (id, pitch_id, customer_id, customer_email, "
                    "start_at, end_at, hours, price, status, payment_reference, created_at, "
                    "expires_at) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "on conflict (id) do update set status = excluded.status, "
                    "payment_reference = excluded.payment_reference",
                    (
                        reservation.id,
                        reservation.pitch_id,
                        reservation.customer_id,
                        reservation.customer_email,
                        reservation.start,
                        reservation.end,
                        reservation.hours,
                        reservation.price,
                        reservation.status.value,
                        reservation.payment_reference,
                        reservation.created_at,
                        reservation.expires_at,
                    ),
                )
        except errors.ExclusionViolation as exc:
            raise SlotUnavailableError("Slot already booked") from exc

    def get(self, reservation_id: int) -> Reservation:
        with self._db.connection() as conn:
            row = conn.execute(
                f"select {RESERVATION_COLUMNS} from booking.reservations where id = %s",
                (reservation_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"Reservation {reservation_id} not found")
        return reservation_from(row)

    def list_for_pitch(self, pitch_id: int) -> list[Reservation]:
        return self._select("pitch_id = %s", pitch_id)

    def list_for_customer(self, customer_id: UserId) -> list[Reservation]:
        return self._select("customer_id = %s", customer_id)

    def _select(self, condition: str, value: object) -> list[Reservation]:
        with self._db.connection() as conn:
            rows = conn.execute(
                f"select {RESERVATION_COLUMNS} from booking.reservations "
                f"where {condition} order by start_at, id",
                (value,),
            ).fetchall()
        return [reservation_from(row) for row in rows]


class PostgresUnitOfWork(UnitOfWork):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    @contextmanager
    def locking_pitch(self, pitch_id: int) -> Iterator[None]:
        with self._db.transaction() as conn:
            conn.execute("select id from booking.pitches where id = %s for update", (pitch_id,))
            yield
