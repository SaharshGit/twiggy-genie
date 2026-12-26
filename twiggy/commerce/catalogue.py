"""Finding food: search with filters, and one restaurant's menu.

Restaurant descriptions are left out of every result on purpose: some contain prompt injections, and these results
are read by AI models.
"""

import re
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import false, select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.commerce import policy
from twiggy.commerce.eta import CITY_CENTRES, Point, distance_km, travel_minutes
from twiggy.commerce.profile import require_food_profile
from twiggy.db.models import Dish, Restaurant, User, VegType
from twiggy.errors import NotFound


class Cuisine(StrEnum):
    BIRYANI = "Biryani"
    CHINESE = "Chinese"
    DESSERTS = "Desserts"
    HEALTHY = "Healthy"
    NORTH_INDIAN = "North Indian"
    SEAFOOD = "Seafood"
    SOUTH_INDIAN = "South Indian"
    STREET_FOOD = "Street Food"


# The search inputs, used by both the API and the MCP tool. Assistants read the descriptions.
DishWords = Annotated[str, Field(max_length=100, description="Words in the dish name, e.g. 'paneer biryani'. Not a diet or "
                                                         "allergy, such as 'jain' or 'gluten free'")]
RestaurantWords = Annotated[str, Field(max_length=100, description="Words in the restaurant name")]
Price = Annotated[int, Field(gt=0, description="Highest price of one dish, in rupees")]
Rating = Annotated[float, Field(ge=0, le=5, description="Lowest restaurant rating")]
Spice = Annotated[int, Field(ge=0, le=5, description="0 is not spicy, 5 is the hottest")]
Eta = Annotated[int, Field(gt=0, description="Longest delivery time: preparing plus travelling")]
Sort = Annotated[Literal["rating", "price", "eta"], Field(description="Best rated, cheapest or fastest first")]
Limit = Annotated[int, Field(ge=1, le=20, description="How many restaurants to return")]


class SearchFilters(BaseModel):
    """Everything is optional. A dish must match all the filters that are given."""

    model_config = ConfigDict(extra="forbid")  # a misspelt filter is an error, not silently ignored

    dish: DishWords | None = None
    restaurant: RestaurantWords | None = None
    cuisine: Cuisine | None = None
    veg_only: bool = False  # no egg, no meat
    max_price: Price | None = None
    min_rating: Rating | None = None
    min_spice: Spice | None = None
    max_spice: Spice | None = None
    max_eta_minutes: Eta | None = None
    open_only: bool = True  # closed restaurants can't take orders
    sort: Sort = "rating"
    limit: Limit = 5


class DishInfo(BaseModel):
    id: str
    name: str
    price: int
    veg_type: VegType
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    rating: float
    eta_minutes: int | None  # None: this restaurant is in another city, so it can't deliver to you


class MenuDish(DishInfo):
    allowed: bool  # may this user order it?
    blocked_because: list[str]


class RestaurantInfo(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    distance_km: float  # from the centre of your city


class RestaurantMatch(RestaurantInfo):
    matching_dishes: int  # how many dishes matched; `dishes` holds only the first few
    dishes: list[DishInfo]


class SearchResult(BaseModel):
    """Holds only dishes this user may eat."""

    matching_restaurants: int  # how many matched in all, even if `restaurants` was cut to the limit
    restaurants: list[RestaurantMatch]
    # Dishes that fitted the search but not the user, and why. Without this, an assistant would have to
    # say "there's no Chinese food" when the truth is "it all contains soy".
    hidden_dishes: int
    hidden_because: list[str]


class Menu(BaseModel):
    restaurant: RestaurantInfo
    dishes: list[MenuDish]


DISHES_SHOWN = 5  # per restaurant, in search results; get_menu has them all


def _name_has_words(column, text: str):
    """Every word must start a word in the name, in any order; numbers must match exactly.

    So 'biryanis' finds 'Paneer Biryani', but 'Dosa Junction 7' doesn't find 'Dosa Junction 97'.
    """
    words = re.findall(r"\w+", text.lower())  # letters and digits only, so the text can't act as a pattern
    if not words:
        return [false()]
    # In a Postgres pattern, \m is the start of a word and \M the end.
    return [column.regexp_match(rf"\m{w}\M" if w.isdigit() else rf"\m{w.removesuffix('s') if len(w) > 3 else w}", "i")
            for w in words]


def _dish_fields(dish: Dish, travel: int | None) -> dict:
    return dict(id=dish.id, name=dish.name, price=dish.price, veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly, spice_level=dish.spice_level, allergens=dish.allergens,
                rating=dish.rating, eta_minutes=None if travel is None else dish.prep_minutes + travel)


def _restaurant_fields(restaurant: Restaurant, km: float) -> dict:
    return dict(id=restaurant.id, name=restaurant.name, city=restaurant.city, cuisine=restaurant.cuisine,
                rating=restaurant.rating, is_open=restaurant.is_open, open_hours=restaurant.open_hours,
                distance_km=round(km, 1))


async def search_restaurants(db: AsyncSession, user: User, filters: SearchFilters) -> SearchResult:
    """Restaurants in the user's city that have at least one dish that matches every filter and is safe for them."""
    require_food_profile(user)
    deliver_to = CITY_CENTRES[user.city]
    f = filters
    query = select(Restaurant, Dish).join(Dish, Dish.restaurant_id == Restaurant.id).where(
        Restaurant.city == user.city)
    if f.open_only:
        query = query.where(Restaurant.is_open)
    if f.dish:
        query = query.where(*_name_has_words(Dish.name, f.dish))
    if f.restaurant:
        query = query.where(*_name_has_words(Restaurant.name, f.restaurant))
    if f.cuisine:
        query = query.where(Restaurant.cuisine == f.cuisine)
    if f.veg_only:
        query = query.where(Dish.veg_type == VegType.VEG)
    if f.max_price is not None:
        query = query.where(Dish.price <= f.max_price)
    if f.min_rating is not None:
        query = query.where(Restaurant.rating >= f.min_rating)
    if f.min_spice is not None:
        query = query.where(Dish.spice_level >= f.min_spice)
    if f.max_spice is not None:
        query = query.where(Dish.spice_level <= f.max_spice)

    # Delivery time depends on where the user is, so it's worked out here. One city has at most 500 dishes.
    hidden: list[list[str]] = []
    found: dict[str, tuple[Restaurant, float, list[DishInfo]]] = {}
    for restaurant, dish in await db.execute(query):
        if restaurant.id not in found:
            km = distance_km(Point(restaurant.lat, restaurant.lng), deliver_to)
            found[restaurant.id] = (restaurant, km, [])
        _, km, dishes = found[restaurant.id]
        info = DishInfo(**_dish_fields(dish, travel_minutes(km)))
        if f.max_eta_minutes is not None and info.eta_minutes > f.max_eta_minutes:
            continue
        if reasons := policy.dish_problems(user, dish):
            hidden.append(reasons)
        else:
            dishes.append(info)

    # Ids break ties, so the same search always gives the same order.
    dish_order = {
        "rating": lambda d: (-d.rating, d.id),
        "price": lambda d: (d.price, d.id),
        "eta": lambda d: (d.eta_minutes, d.id),
    }[f.sort]
    matches = []
    for restaurant, km, dishes in found.values():
        if dishes:
            dishes.sort(key=dish_order)
            matches.append(RestaurantMatch(**_restaurant_fields(restaurant, km), matching_dishes=len(dishes),
                                           dishes=dishes[:DISHES_SHOWN]))
    matches.sort(key={
        "rating": lambda r: (-r.rating, r.id),
        "price": lambda r: (r.dishes[0].price, r.id),
        "eta": lambda r: (r.dishes[0].eta_minutes, r.id),
    }[f.sort])
    return SearchResult(matching_restaurants=len(matches), restaurants=matches[:f.limit], hidden_dishes=len(hidden),
                        hidden_because=sorted({reason for reasons in hidden for reason in reasons}))


async def get_menu(db: AsyncSession, user: User, restaurant_id: str) -> Menu:
    """Every dish of one restaurant, including those this user can't have, which are marked with the reasons."""
    require_food_profile(user)
    restaurant = await db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise NotFound(f"There is no restaurant with id {restaurant_id}.")
    km = distance_km(Point(restaurant.lat, restaurant.lng), CITY_CENTRES[user.city])
    travel = travel_minutes(km) if restaurant.city == user.city else None
    dishes = await db.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id))
    marked = []
    for dish in dishes:
        reasons = policy.problems(user, restaurant, dish)
        marked.append(MenuDish(**_dish_fields(dish, travel), allowed=not reasons, blocked_because=reasons))
    return Menu(restaurant=RestaurantInfo(**_restaurant_fields(restaurant, km)), dishes=marked)
