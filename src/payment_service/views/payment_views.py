from pydantic import BaseModel, Field, field_validator

from payment_service.domain.payment import ChargeRequest, Payment


class CreatePaymentRequest(BaseModel):
    amount_kurus: int = Field(gt=0)
    card_number: str
    reference: str = Field(min_length=1, max_length=100)

    @field_validator("card_number")
    @classmethod
    def sixteen_digits(cls, value: str) -> str:
        digits = value.replace(" ", "")
        if not (digits.isdigit() and len(digits) == 16):
            raise ValueError("card_number must be 16 digits")
        return digits

    def to_domain(self) -> ChargeRequest:
        return ChargeRequest(self.amount_kurus, self.card_number, self.reference)


class PaymentView(BaseModel):
    payment_id: str
    status: str
    amount_kurus: int
    reference: str

    @classmethod
    def of(cls, payment: Payment) -> "PaymentView":
        return cls(
            payment_id=payment.payment_id,
            status=payment.status.value,
            amount_kurus=payment.amount_kurus,
            reference=payment.reference,
        )


class ErrorView(BaseModel):
    detail: str
    code: str


class HealthView(BaseModel):
    status: str
