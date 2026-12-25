"""Preview and place an order. The logic is in twiggy/commerce/checkout.py."""

from fastapi import APIRouter
from pydantic import BaseModel

from twiggy.api.deps import CurrentUser, Db
from twiggy.commerce import checkout
from twiggy.commerce.checkout import PlaceResult, Preview

router = APIRouter(prefix="/orders", tags=["orders"])


class PlaceOrder(BaseModel):
    confirmation_id: str


@router.post("/preview")
async def preview(db: Db, user: CurrentUser) -> Preview:
    """See exactly what would be ordered, and get a confirmation id. Nothing is ordered."""
    return await checkout.preview_order(db, user)


@router.post("")
async def place(db: Db, user: CurrentUser, body: PlaceOrder) -> PlaceResult:
    """Order what was previewed. Above ₹2,000, the first call returns a second id instead of ordering."""
    return await checkout.place_order(db, user, body.confirmation_id)
