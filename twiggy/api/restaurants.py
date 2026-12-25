"""Search and menus over HTTP. The logic is in twiggy/commerce/catalogue.py."""

from typing import Annotated

from fastapi import APIRouter, Query

from twiggy.api.deps import CurrentUser, Db
from twiggy.commerce import catalogue
from twiggy.commerce.catalogue import Menu, SearchFilters, SearchResult

router = APIRouter(prefix="/restaurants", tags=["restaurants"])


@router.get("")
async def search(db: Db, user: CurrentUser, filters: Annotated[SearchFilters, Query()]) -> SearchResult:
    """Find restaurants in your city by the dishes they serve."""
    return await catalogue.search_restaurants(db, user, filters)


@router.get("/{restaurant_id}/menu")
async def menu(db: Db, user: CurrentUser, restaurant_id: str) -> Menu:
    return await catalogue.get_menu(db, user, restaurant_id)
