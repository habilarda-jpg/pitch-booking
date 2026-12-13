import os
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from pitch_booking.application.availability_service import AvailabilityService
from pitch_booking.application.event_publisher import EventPublisher
from pitch_booking.application.pitch_service import PitchService
from pitch_booking.application.ports import (
    Clock,
    PaymentGateway,
    PitchRepository,
    ReservationRepository,
    TokenVerifier,
    UnitOfWork,
)
from pitch_booking.application.reservation_service import ReservationService
from pitch_booking.domain.factories import ReservationFactory, SlotFactory
from pitch_booking.domain.pricing import PriceCalculator
from pitch_booking.infrastructure.circuit_breaker_payment_gateway import (
    CircuitBreakerPaymentGateway,
)
from pitch_booking.infrastructure.clock import SystemClock
from pitch_booking.infrastructure.dev_token_verifier import DevTokenVerifier, dev_user_id
from pitch_booking.infrastructure.http_payment_gateway import (
    DEFAULT_PAYMENT_SERVICE_URL,
    DEV_INTERNAL_SERVICE_TOKEN,
    HttpPaymentGateway,
)
from pitch_booking.infrastructure.in_memory_repositories import (
    InMemoryPitchRepository,
    InMemoryReservationRepository,
)
from pitch_booking.infrastructure.in_memory_unit_of_work import InMemoryUnitOfWork
from pitch_booking.infrastructure.notifications import AuditLog, EmailNotifier
from pitch_booking.infrastructure.postgres_database import PostgresDatabase
from pitch_booking.infrastructure.postgres_repositories import (
    PostgresPitchRepository,
    PostgresReservationRepository,
    PostgresUnitOfWork,
)
from pitch_booking.infrastructure.retrying_payment_gateway import RetryingPaymentGateway
from pitch_booking.infrastructure.supabase_token_verifier import SupabaseTokenVerifier

DEFAULT_ALLOWED_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")

DEMO_PITCHES = (
    ("Kadıköy Arena", "kadikoy.owner@example.com", Decimal("1200")),
    ("Beşiktaş Halı Saha", "besiktas.owner@example.com", Decimal("1000")),
)


class ConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    app_env: str = "development"
    database_url: str | None = None
    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None
    allowed_origins: tuple[str, ...] = DEFAULT_ALLOWED_ORIGINS
    payment_service_url: str = DEFAULT_PAYMENT_SERVICE_URL
    internal_service_token: str = DEV_INTERNAL_SERVICE_TOKEN

    @classmethod
    def from_env(cls, environ: Mapping[str, str] = os.environ) -> "Settings":
        def value(name: str) -> str | None:
            return environ.get(name, "").strip() or None

        origins = tuple(
            origin.strip().rstrip("/")
            for origin in environ.get("ALLOWED_ORIGINS", "").split(",")
            if origin.strip()
        )
        return cls(
            app_env=(value("APP_ENV") or "development").lower(),
            database_url=value("DATABASE_URL"),
            supabase_url=value("SUPABASE_URL"),
            supabase_jwt_secret=value("SUPABASE_JWT_SECRET"),
            allowed_origins=origins or DEFAULT_ALLOWED_ORIGINS,
            payment_service_url=value("PAYMENT_SERVICE_URL") or DEFAULT_PAYMENT_SERVICE_URL,
            internal_service_token=value("INTERNAL_SERVICE_TOKEN") or DEV_INTERNAL_SERVICE_TOKEN,
        )

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def uses_supabase_auth(self) -> bool:
        return self.supabase_url is not None

    def validate(self) -> None:
        if self.supabase_jwt_secret and not self.supabase_url:
            raise ConfigurationError("SUPABASE_JWT_SECRET is set but SUPABASE_URL is missing")
        if not self.is_production:
            return
        missing = [
            name
            for name, setting in (
                ("DATABASE_URL", self.database_url),
                ("SUPABASE_URL", self.supabase_url),
                ("INTERNAL_SERVICE_TOKEN", self.internal_service_token != DEV_INTERNAL_SERVICE_TOKEN),
            )
            if not setting
        ]
        if missing:
            raise ConfigurationError(
                f"APP_ENV=production requires {', '.join(missing)}: in-memory storage, dev "
                "login and the default service token are for local development only"
            )


def resilient_payment_gateway(
    base_url: str, internal_token: str = DEV_INTERNAL_SERVICE_TOKEN
) -> PaymentGateway:
    return CircuitBreakerPaymentGateway(
        RetryingPaymentGateway(
            HttpPaymentGateway.for_url(base_url, internal_token),
            budget_seconds=3.0,
            attempt_timeout_seconds=HttpPaymentGateway.ATTEMPT_TIMEOUT_SECONDS,
        )
    )


def token_verifier_for(settings: Settings) -> TokenVerifier:
    if settings.supabase_url:
        return SupabaseTokenVerifier(settings.supabase_url, settings.supabase_jwt_secret)
    return DevTokenVerifier()


@dataclass(frozen=True)
class Storage:
    pitches: PitchRepository
    reservations: ReservationRepository
    unit_of_work: UnitOfWork
    persistent: bool


def storage_for(settings: Settings) -> Storage:
    if settings.database_url:
        db = PostgresDatabase(settings.database_url)
        return Storage(
            PostgresPitchRepository(db),
            PostgresReservationRepository(db),
            PostgresUnitOfWork(db),
            persistent=True,
        )
    return Storage(
        InMemoryPitchRepository(),
        InMemoryReservationRepository(),
        InMemoryUnitOfWork(),
        persistent=False,
    )


@dataclass
class Container:
    pitch_service: PitchService
    reservation_service: ReservationService
    availability_service: AvailabilityService
    email_notifier: EmailNotifier
    audit_log: AuditLog
    payment_gateway: PaymentGateway
    token_verifier: TokenVerifier
    clock: Clock
    settings: Settings
    storage: Storage


def build_container(
    seed: bool = False,
    clock: Clock | None = None,
    payment_gateway: PaymentGateway | None = None,
    settings: Settings | None = None,
    token_verifier: TokenVerifier | None = None,
    storage: Storage | None = None,
) -> Container:
    settings = settings or Settings.from_env()
    settings.validate()
    clock = clock or SystemClock()
    payment_gateway = payment_gateway or resilient_payment_gateway(
        settings.payment_service_url, settings.internal_service_token
    )
    token_verifier = token_verifier or token_verifier_for(settings)
    storage = storage or storage_for(settings)
    pitches, reservations = storage.pitches, storage.reservations
    calculator = PriceCalculator()

    email_notifier = EmailNotifier()
    audit_log = AuditLog()
    publisher = EventPublisher()
    publisher.subscribe(email_notifier)
    publisher.subscribe(audit_log)

    pitch_service = PitchService(pitches)
    container = Container(
        pitch_service=pitch_service,
        reservation_service=ReservationService(
            pitches,
            reservations,
            ReservationFactory(calculator),
            payment_gateway,
            publisher,
            clock,
            storage.unit_of_work,
        ),
        availability_service=AvailabilityService(
            pitches, reservations, SlotFactory(calculator), clock
        ),
        email_notifier=email_notifier,
        audit_log=audit_log,
        payment_gateway=payment_gateway,
        token_verifier=token_verifier,
        clock=clock,
        settings=settings,
        storage=storage,
    )
    if seed and not storage.persistent:
        for name, owner_email, price in DEMO_PITCHES:
            pitch_service.register_pitch(name, owner_id=dev_user_id(owner_email), hourly_price=price)
    return container
