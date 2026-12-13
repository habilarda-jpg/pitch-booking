import os
from collections.abc import Mapping
from dataclasses import dataclass

from payment_service.application.card_service import CardService
from payment_service.application.ports import CardRepository, Clock, TokenVerifier, WalletLedger
from payment_service.application.wallet_service import WalletService
from payment_service.domain.bank import FakeBank
from payment_service.infrastructure.clock import SystemClock
from payment_service.infrastructure.dev_token_verifier import DevTokenVerifier
from payment_service.infrastructure.fault_injection import FaultInjector, FaultSettings
from payment_service.infrastructure.in_memory_store import (
    InMemoryCardRepository,
    InMemoryWalletLedger,
)
from payment_service.infrastructure.postgres_store import (
    PaymentDatabase,
    PostgresCardRepository,
    PostgresWalletLedger,
)
from payment_service.infrastructure.supabase_token_verifier import SupabaseTokenVerifier

DEV_INTERNAL_SERVICE_TOKEN = "dev-internal-service-token"
DEFAULT_ALLOWED_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


class ConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class PaymentSettings:
    app_env: str = "development"
    database_url: str | None = None
    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None
    internal_service_token: str = DEV_INTERNAL_SERVICE_TOKEN
    allowed_origins: tuple[str, ...] = DEFAULT_ALLOWED_ORIGINS

    @classmethod
    def from_env(cls, environ: Mapping[str, str] = os.environ) -> "PaymentSettings":
        def value(name: str) -> str | None:
            return environ.get(name, "").strip() or None

        origins = tuple(
            origin.strip().rstrip("/")
            for origin in environ.get("ALLOWED_ORIGINS", "").split(",")
            if origin.strip()
        )
        return cls(
            app_env=(value("APP_ENV") or "development").lower(),
            database_url=value("PAYMENT_DATABASE_URL"),
            supabase_url=value("SUPABASE_URL"),
            supabase_jwt_secret=value("SUPABASE_JWT_SECRET"),
            internal_service_token=value("INTERNAL_SERVICE_TOKEN") or DEV_INTERNAL_SERVICE_TOKEN,
            allowed_origins=origins or DEFAULT_ALLOWED_ORIGINS,
        )

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def validate(self) -> None:
        if self.supabase_jwt_secret and not self.supabase_url:
            raise ConfigurationError("SUPABASE_JWT_SECRET is set but SUPABASE_URL is missing")
        if not self.is_production:
            return
        missing = [
            name
            for name, ok in (
                ("PAYMENT_DATABASE_URL", self.database_url),
                ("SUPABASE_URL", self.supabase_url),
                ("INTERNAL_SERVICE_TOKEN", self.internal_service_token != DEV_INTERNAL_SERVICE_TOKEN),
            )
            if not ok
        ]
        if missing:
            raise ConfigurationError(
                f"APP_ENV=production requires {', '.join(missing)}: the in-memory store, dev "
                "login and the default service token are for local development only"
            )


@dataclass(frozen=True)
class PaymentStorage:
    cards: CardRepository
    ledger: WalletLedger
    persistent: bool


def storage_for(settings: PaymentSettings) -> PaymentStorage:
    if settings.database_url:
        db = PaymentDatabase(settings.database_url)
        return PaymentStorage(PostgresCardRepository(db), PostgresWalletLedger(db), persistent=True)
    return PaymentStorage(InMemoryCardRepository(), InMemoryWalletLedger(), persistent=False)


def token_verifier_for(settings: PaymentSettings) -> TokenVerifier:
    if settings.supabase_url:
        return SupabaseTokenVerifier(settings.supabase_url, settings.supabase_jwt_secret)
    return DevTokenVerifier()


@dataclass
class PaymentContainer:
    cards: CardService
    wallet: WalletService
    token_verifier: TokenVerifier
    faults: FaultInjector
    settings: PaymentSettings
    storage: PaymentStorage


def build_container(
    settings: PaymentSettings | None = None,
    storage: PaymentStorage | None = None,
    token_verifier: TokenVerifier | None = None,
    faults: FaultInjector | None = None,
    clock: Clock | None = None,
    bank: FakeBank | None = None,
) -> PaymentContainer:
    settings = settings or PaymentSettings.from_env()
    settings.validate()
    storage = storage or storage_for(settings)
    clock = clock or SystemClock()
    bank = bank or FakeBank()
    cards = CardService(storage.cards, bank, clock)
    return PaymentContainer(
        cards=cards,
        wallet=WalletService(storage.ledger, cards, bank, clock),
        token_verifier=token_verifier or token_verifier_for(settings),
        faults=faults or FaultInjector(FaultSettings.from_env()),
        settings=settings,
        storage=storage,
    )
