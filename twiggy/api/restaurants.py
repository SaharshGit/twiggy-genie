"""Search and menus over HTTP. The logic is in twiggy/commerce/catalogue.py."""

from typing import Annotated

from fastapi import APIRouter, Query

from twiggy.api.deps import Db
from twiggy.commerce import catalogue
from twiggy.commerce.catalogue import Menu, SearchFilters, SearchResult
from twiggy.commerce.eta import CITY_CENTRES, City

router = APIRouter(prefix="/restaurants", tags=["restaurants"])


class SearchQuery(SearchFilters):
    city: City  # until stage 5 (login), when it comes from the user's profile


@router.get("")
async def search(db: Db, query: Annotated[SearchQuery, Query()]) -> SearchResult:
    """Find restaurants by the dishes they serve. Delivery times are to the city centre for now."""
    return await catalogue.search_restaurants(db, query.city, CITY_CENTRES[query.city], query)


@router.get("/{restaurant_id}/menu")
async def menu(db: Db, restaurant_id: str) -> Menu:
    return await catalogue.get_menu(db, restaurant_id)
