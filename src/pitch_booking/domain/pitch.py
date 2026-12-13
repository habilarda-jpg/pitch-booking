from dataclasses import dataclass
from decimal import Decimal

from pitch_booking.domain.errors import InvalidReservationError, PermissionDeniedError
from pitch_booking.domain.user import UserId


@dataclass
class Pitch:
    id: int
    name: str
    owner_id: UserId
    hourly_price: Decimal

    def is_owned_by(self, user_id: UserId) -> bool:
        return user_id == self.owner_id

    def change_price(self, owner_id: UserId, new_price: Decimal) -> None:
        if not self.is_owned_by(owner_id):
            raise PermissionDeniedError("Only the pitch owner can change its price")
        if new_price <= 0:
            raise InvalidReservationError("Hourly price must be positive")
        self.hourly_price = new_price
