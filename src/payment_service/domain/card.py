from dataclasses import dataclass

from payment_service.domain.user import UserId


@dataclass(frozen=True)
class Card:
    card_id: str
    user_id: UserId
    token: str
    brand: str
    last4: str
    expiry_month: int
    expiry_year: int

    @property
    def masked(self) -> str:
        return f"•••• {self.last4}"

    def belongs_to(self, user_id: UserId) -> bool:
        return user_id == self.user_id
