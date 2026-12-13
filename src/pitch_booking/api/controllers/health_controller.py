from fastapi import APIRouter

from pitch_booking.api.views.health_views import HealthView

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthView)
def health() -> HealthView:
    return HealthView(status="ok")
