from fastapi import APIRouter, Response, status

from payment_service.controllers.dependencies import ContainerDep, CurrentUser
from payment_service.views.payment_views import CardCreateRequest, CardView, ErrorView

router = APIRouter(prefix="/v1/cards", tags=["cards"])


@router.post("", response_model=CardView, status_code=status.HTTP_201_CREATED, responses={422: {"model": ErrorView}})
def add_card(body: CardCreateRequest, user: CurrentUser, c: ContainerDep) -> CardView:
    card = c.cards.add_card(
        user.user_id, body.card_number, body.holder_name, body.expiry_month, body.expiry_year
    )
    return CardView.of(card)


@router.get("", response_model=list[CardView])
def list_cards(user: CurrentUser, c: ContainerDep) -> list[CardView]:
    return [CardView.of(card) for card in c.cards.list_cards(user.user_id)]


@router.delete("/{card_id}", status_code=status.HTTP_204_NO_CONTENT, responses={404: {"model": ErrorView}})
def delete_card(card_id: str, user: CurrentUser, c: ContainerDep) -> Response:
    c.cards.delete_card(user.user_id, card_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
