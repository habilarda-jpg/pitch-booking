from dataclasses import dataclass


@dataclass(frozen=True)
class BankDecision:
    approved: bool
    reason: str = ""


class FakeBank:
    DECLINED_SUFFIX = "0002"

    def authorize(self, card_number: str, amount_kurus: int) -> BankDecision:
        if not (card_number.isdigit() and len(card_number) == 16):
            return BankDecision(False, "Invalid card number")
        if card_number.endswith(self.DECLINED_SUFFIX):
            return BankDecision(False, "Insufficient funds")
        if amount_kurus <= 0:
            return BankDecision(False, "Invalid amount")
        return BankDecision(True)
