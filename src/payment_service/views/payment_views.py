from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from payment_service.application.wallet_service import Receipt, WalletStatement
from payment_service.domain.card import Card
from payment_service.domain.wallet import LedgerEntry


class CardCreateRequest(BaseModel):
    card_number: str
    holder_name: str = Field(min_length=1, max_length=60)
    expiry_month: int = Field(ge=1, le=12)
    expiry_year: int = Field(ge=2000, le=2100)

    @field_validator("card_number")
    @classmethod
    def sixteen_digits(cls, value: str) -> str:
        digits = value.replace(" ", "")
        if not (digits.isdigit() and len(digits) == 16):
            raise ValueError("card_number must be 16 digits")
        return digits


class CardView(BaseModel):
    card_id: str
    brand: str
    last4: str
    masked: str
    expiry_month: int
    expiry_year: int

    @classmethod
    def of(cls, card: Card) -> "CardView":
        return cls(
            card_id=card.card_id,
            brand=card.brand,
            last4=card.last4,
            masked=card.masked,
            expiry_month=card.expiry_month,
            expiry_year=card.expiry_year,
        )


class TopUpRequest(BaseModel):
    card_id: str = Field(min_length=1, max_length=64)
    amount_kurus: int = Field(gt=0)


class WalletOperationRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    amount_kurus: int = Field(gt=0)
    reference: str = Field(min_length=1, max_length=100)


class LedgerEntryView(BaseModel):
    entry_id: str
    type: str
    amount_kurus: int
    signed_amount_kurus: int
    reference: str
    created_at: datetime

    @classmethod
    def of(cls, entry: LedgerEntry) -> "LedgerEntryView":
        return cls(
            entry_id=entry.entry_id,
            type=entry.type.value,
            amount_kurus=entry.amount_kurus,
            signed_amount_kurus=entry.signed_amount,
            reference=entry.reference,
            created_at=entry.created_at,
        )


class ReceiptView(LedgerEntryView):
    balance_kurus: int

    @classmethod
    def of_receipt(cls, receipt: Receipt) -> "ReceiptView":
        return cls(**LedgerEntryView.of(receipt.entry).model_dump(), balance_kurus=receipt.balance_kurus)


class WalletView(BaseModel):
    balance_kurus: int
    entries: list[LedgerEntryView]

    @classmethod
    def of(cls, statement: WalletStatement) -> "WalletView":
        return cls(
            balance_kurus=statement.balance_kurus,
            entries=[LedgerEntryView.of(e) for e in statement.entries],
        )


class ErrorView(BaseModel):
    detail: str
    code: str


class InsufficientBalanceView(ErrorView):
    balance_kurus: int
    required_kurus: int


class HealthView(BaseModel):
    status: str
