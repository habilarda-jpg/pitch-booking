import secrets
from dataclasses import dataclass
from datetime import date

from payment_service.domain.errors import InvalidCardError


@dataclass(frozen=True)
class BankDecision:
    approved: bool
    reason: str = ""


@dataclass(frozen=True)
class CardToken:
    token: str
    brand: str
    last4: str


def normalise_card_number(card_number: str) -> str:
    return card_number.replace(" ", "")


def is_valid_card_number(card_number: str) -> bool:
    digits = normalise_card_number(card_number)
    return digits.isdigit() and len(digits) == 16


def card_brand(card_number: str) -> str:
    if card_number.startswith("4"):
        return "VISA"
    if card_number[:2] in {"51", "52", "53", "54", "55"} or 2221 <= int(card_number[:4]) <= 2720:
        return "MASTERCARD"
    if card_number.startswith("9792"):
        return "TROY"
    return "CARD"


class FakeBank:
    DECLINED_SUFFIX = "0002"
    APPROVING = "tok_ok_"
    DECLINING = "tok_dec_"

    def tokenize(self, card_number: str, expiry_month: int, expiry_year: int, today: date) -> CardToken:
        digits = normalise_card_number(card_number)
        if not is_valid_card_number(digits):
            raise InvalidCardError("Card number must have 16 digits")
        if not 1 <= expiry_month <= 12:
            raise InvalidCardError("Expiry month must be between 1 and 12")
        if (expiry_year, expiry_month) < (today.year, today.month):
            raise InvalidCardError("This card has expired")
        prefix = self.DECLINING if digits.endswith(self.DECLINED_SUFFIX) else self.APPROVING
        return CardToken(prefix + secrets.token_hex(12), card_brand(digits), digits[-4:])

    def charge(self, token: str, amount_kurus: int) -> BankDecision:
        if amount_kurus <= 0:
            return BankDecision(False, "Invalid amount")
        if token.startswith(self.DECLINING):
            return BankDecision(False, "Insufficient funds")
        if token.startswith(self.APPROVING):
            return BankDecision(True)
        return BankDecision(False, "Unknown card token")
