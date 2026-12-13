from payment_service.application.ports import CardRepository, Clock
from payment_service.domain.bank import FakeBank
from payment_service.domain.card import Card
from payment_service.domain.errors import CardNotFoundError, InvalidCardError
from payment_service.domain.user import UserId


class CardService:
    def __init__(self, cards: CardRepository, bank: FakeBank, clock: Clock) -> None:
        self._cards = cards
        self._bank = bank
        self._clock = clock

    def add_card(
        self, user_id: UserId, card_number: str, holder_name: str, expiry_month: int, expiry_year: int
    ) -> Card:
        if not holder_name.strip():
            raise InvalidCardError("The card holder's name is required")
        token = self._bank.tokenize(card_number, expiry_month, expiry_year, self._clock.now().date())
        card = Card(
            card_id=self._cards.next_id(),
            user_id=user_id,
            token=token.token,
            brand=token.brand,
            last4=token.last4,
            expiry_month=expiry_month,
            expiry_year=expiry_year,
        )
        self._cards.add(card)
        return card

    def list_cards(self, user_id: UserId) -> list[Card]:
        return self._cards.list_for_user(user_id)

    def owned_card(self, user_id: UserId, card_id: str) -> Card:
        card = self._cards.get(card_id)
        if card is None or not card.belongs_to(user_id):
            raise CardNotFoundError(f"Card {card_id} not found")
        return card

    def delete_card(self, user_id: UserId, card_id: str) -> None:
        self._cards.delete(self.owned_card(user_id, card_id).card_id)
