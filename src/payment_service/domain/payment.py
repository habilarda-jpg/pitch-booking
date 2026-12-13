import hashlib
from dataclasses import dataclass
from enum import StrEnum


class PaymentStatus(StrEnum):
    APPROVED = "APPROVED"


@dataclass(frozen=True)
class ChargeRequest:
    amount_kurus: int
    card_number: str
    reference: str

    def fingerprint(self) -> str:
        raw = f"{self.amount_kurus}|{self.card_number}|{self.reference}"
        return hashlib.sha256(raw.encode()).hexdigest()


@dataclass(frozen=True)
class Payment:
    payment_id: str
    idempotency_key: str
    request_fingerprint: str
    amount_kurus: int
    reference: str
    card_last4: str
    status: PaymentStatus
