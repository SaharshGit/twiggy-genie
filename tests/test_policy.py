"""The safety rules, checked for every diet and allergen against every dish in the dataset.

`unsafe` below states the rules a second time, straight from the raw dataset, so a mistake in policy.py can't hide.
"""

import json
from itertools import combinations

import pytest

from twiggy.commerce import policy
from twiggy.db.models import Diet, Dish, Restaurant, User
from twiggy.db.seed import DATASET
from twiggy.errors import ProfileIncomplete

RESTAURANTS = {r["id"]: r for r in json.loads((DATASET / "restaurants.json").read_text(encoding="utf-8"))}
DISHES = {d["id"]: d for d in json.loads((DATASET / "dishes.json").read_text(encoding="utf-8"))}
ALLERGENS = sorted({a for d in DISHES.values() for a in d["allergens"]})


def unsafe(dish: dict, diet: str, allergens) -> bool:
    if any(a in dish["allergens"] for a in allergens):
        return True
    if diet == "veg":
        return dish["veg_type"] != "veg"
    if diet == "jain":
        return dish["veg_type"] != "veg" or not dish["jain_friendly"]
    if diet == "eggetarian":
        return dish["veg_type"] == "nonveg"
    return False


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_every_dish_for_every_diet_and_allergen_pair(diet):
    dishes = [(raw, Dish(**raw)) for raw in DISHES.values()]
    for allergens in [(), *((a,) for a in ALLERGENS), *combinations(ALLERGENS, 2)]:
        user = User(diet=Diet(diet), allergens=list(allergens), city="Pune")
        for raw, dish in dishes:
            assert bool(policy.dish_problems(user, dish)) == unsafe(raw, diet, allergens), (allergens, raw)


def test_closed_and_other_city_restaurants():
    user = User(diet=Diet.NONVEG, allergens=[], city="Bengaluru")
    for raw in RESTAURANTS.values():
        orderable = raw["is_open"] and raw["city"] == "Bengaluru"
        assert (policy.restaurant_problems(user, Restaurant(**raw)) == []) == orderable, raw


def test_all_reasons_are_given_not_just_the_first():
    user = User(diet=Diet.VEG, allergens=["egg", "soy"], city="Pune")
    dish = Dish(**next(d for d in DISHES.values() if d["name"].startswith("Egg Fried Rice")))
    closed = Restaurant(**RESTAURANTS["R013"])
    assert policy.problems(user, closed, dish) == [
        "contains egg, which you're allergic to",
        "contains soy, which you're allergic to",
        "contains egg, which isn't in your veg diet",
        "the restaurant is closed",
        "the restaurant is in Bengaluru and doesn't deliver to Pune",
    ]


@pytest.mark.parametrize("missing", ["diet", "allergens", "city"])
def test_an_unfinished_profile_is_never_treated_as_safe(missing):
    user = User(**{"diet": Diet.NONVEG, "allergens": [], "city": "Pune"} | {missing: None})
    with pytest.raises(ProfileIncomplete):
        policy.dish_problems(user, Dish(**DISHES["D0001"]))


async def get(client, path, headers, **params):
    response = await client.get(f"/api/restaurants{path}", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("diet, allergens", [("veg", ["peanut"]), ("jain", ["gluten"]), ("eggetarian", []),
                                             ("nonveg", ["shellfish", "egg"])])
async def test_search_returns_exactly_the_safe_dishes(client, new_user, diet, allergens):
    me = await new_user(diet=diet, allergens=allergens, city="Mumbai")
    safe, hidden = {}, 0
    for d in DISHES.values():
        r = RESTAURANTS[d["restaurant_id"]]
        if r["city"] == "Mumbai" and r["is_open"]:
            if unsafe(d, diet, allergens):
                hidden += 1
            else:
                safe[r["id"]] = safe.get(r["id"], 0) + 1
    result = await get(client, "", me, limit=20)
    assert {r["id"]: r["matching_dishes"] for r in result["restaurants"]} == safe
    assert result["hidden_dishes"] == hidden
    assert not any(unsafe(DISHES[d["id"]], diet, allergens) for r in result["restaurants"] for d in r["dishes"])


async def test_search_explains_why_nothing_is_left(client, new_user):
    # Like sample intent 17: all the Chinese food contains soy.
    result = await get(client, "", await new_user(diet="veg", allergens=["soy"], city="Pune"), cuisine="Chinese")
    assert result["restaurants"] == []
    assert result["hidden_dishes"] > 0
    assert "contains soy, which you're allergic to" in result["hidden_because"]


async def test_menu_marks_what_is_blocked(client, new_user):
    menu = await get(client, "/R109/menu", await new_user(diet="veg", allergens=["peanut"]))
    for d in menu["dishes"]:
        assert d["allowed"] == (not unsafe(DISHES[d["id"]], "veg", ["peanut"]))
        assert d["allowed"] == (d["blocked_because"] == [])
    assert {d["allowed"] for d in menu["dishes"]} == {True, False}


async def test_nothing_on_a_closed_menu_is_allowed(client, new_user):
    menu = await get(client, "/R013/menu", await new_user())
    assert all("the restaurant is closed" in d["blocked_because"] for d in menu["dishes"])


async def test_changing_the_profile_changes_the_results_at_once(client, new_user):
    me = await new_user(diet="nonveg")
    assert (await get(client, "", me))["hidden_dishes"] == 0
    await client.patch("/api/profile", json={"diet": "jain"}, headers=me)
    assert (await get(client, "", me))["hidden_dishes"] > 0
