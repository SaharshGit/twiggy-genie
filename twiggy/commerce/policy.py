"""May this user have this dish? The one place that decides.

Search, menus, the cart and checkout all ask here, whoever is calling: the website, an MCP client or Genie. Nothing
the caller sends can loosen a rule: diet, allergens and city come only from the user's saved profile.

Each function returns the reasons against it, in words a user can read. An empty list means it's allowed.
"""

from twiggy.commerce.profile import require_food_profile
from twiggy.db.models import Diet, Dish, Restaurant, User, VegType

# What each diet may eat. A Jain dish must also be marked Jain-friendly.
_MAY_EAT = {
    Diet.VEG: {VegType.VEG},
    Diet.JAIN: {VegType.VEG},
    Diet.EGGETARIAN: {VegType.VEG, VegType.EGG},
    Diet.NONVEG: {VegType.VEG, VegType.EGG, VegType.NONVEG},
}
_WHAT_IT_IS = {VegType.EGG: "contains egg", VegType.NONVEG: "contains meat or seafood"}


def dish_problems(user: User, dish: Dish) -> list[str]:
    """Is it safe for them, and within their diet?"""
    require_food_profile(user)  # without the answers we can't say a dish is safe
    problems = [f"contains {allergen.replace('_', ' ')}, which you're allergic to"
                for allergen in sorted(set(dish.allergens) & set(user.allergens))]
    if dish.veg_type not in _MAY_EAT[user.diet]:
        problems.append(f"{_WHAT_IT_IS[dish.veg_type]}, which isn't in your {user.diet} diet")
    elif user.diet == Diet.JAIN and not dish.jain_friendly:
        problems.append("isn't Jain-friendly")
    return problems


def restaurant_problems(user: User, restaurant: Restaurant) -> list[str]:
    """Can it take an order from them right now?"""
    require_food_profile(user)
    problems = []
    if not restaurant.is_open:
        problems.append("the restaurant is closed")
    if restaurant.city != user.city:
        problems.append(f"the restaurant is in {restaurant.city} and doesn't deliver to {user.city}")
    return problems


def problems(user: User, restaurant: Restaurant, dish: Dish) -> list[str]:
    """Everything that stops this user ordering this dish."""
    return dish_problems(user, dish) + restaurant_problems(user, restaurant)
