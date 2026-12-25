"""Search and menus, checked against the dataset files rather than against our own search code."""

import json

import pytest

from twiggy.commerce.eta import CITY_CENTRES, City, Point, distance_km, travel_minutes
from twiggy.db.seed import DATASET

RESTAURANTS = {r["id"]: r for r in json.loads((DATASET / "restaurants.json").read_text(encoding="utf-8"))}
DISHES = {d["id"]: d for d in json.loads((DATASET / "dishes.json").read_text(encoding="utf-8"))}


@pytest.fixture
def search(client, new_user):
    async def run(city, **params):
        return await _search(client, await new_user(city=city), **params)

    return run


async def _search(client, headers, **params):
    response = await client.get("/api/restaurants", params={"limit": 20, **params}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def eta(dish) -> int:
    r = RESTAURANTS[dish["restaurant_id"]]
    return dish["prep_minutes"] + travel_minutes(distance_km(Point(r["lat"], r["lng"]), CITY_CENTRES[r["city"]]))


# Each filter, and the same rule written directly against the dataset.
FILTERS = [
    ({}, lambda d, r: True),
    ({"cuisine": "Chinese"}, lambda d, r: r["cuisine"] == "Chinese"),
    ({"veg_only": True}, lambda d, r: d["veg_type"] == "veg"),
    ({"max_price": 200}, lambda d, r: d["price"] <= 200),
    ({"min_rating": 4.5}, lambda d, r: r["rating"] >= 4.5),
    ({"min_spice": 4}, lambda d, r: d["spice_level"] >= 4),
    ({"max_spice": 0}, lambda d, r: d["spice_level"] == 0),
    ({"max_eta_minutes": 30}, lambda d, r: eta(d) <= 30),
    ({"dish": "fried rice"}, lambda d, r: "Fried Rice" in d["name"]),
    ({"veg_only": True, "max_price": 300, "min_spice": 3, "max_eta_minutes": 30},
     lambda d, r: d["veg_type"] == "veg" and d["price"] <= 300 and d["spice_level"] >= 3 and eta(d) <= 30),
]


@pytest.mark.parametrize("city", ["Bengaluru", "Delhi"])
@pytest.mark.parametrize("params, rule", FILTERS, ids=lambda v: "+".join(v) or "none" if isinstance(v, dict) else "")
async def test_filters_find_exactly_the_right_dishes(search, city, params, rule):
    expected = {}
    for d in DISHES.values():
        r = RESTAURANTS[d["restaurant_id"]]
        if r["city"] == city and r["is_open"] and rule(d, r):
            expected[r["id"]] = expected.get(r["id"], 0) + 1
    assert expected, "this case tests nothing: no dish in the dataset matches"

    result = await search(city=city, **params)
    assert {r["id"]: r["matching_dishes"] for r in result["restaurants"]} == expected
    assert result["matching_restaurants"] == len(expected)
    for r in result["restaurants"]:
        for d in r["dishes"]:
            assert rule(DISHES[d["id"]], RESTAURANTS[r["id"]])
            assert d["eta_minutes"] == eta(DISHES[d["id"]])


async def test_closed_restaurants_are_hidden_unless_asked_for(search):
    assert "R013" not in {r["id"] for r in (await search(city="Bengaluru"))["restaurants"]}
    everything = await search(city="Bengaluru", open_only=False)
    assert {r["id"]: r["is_open"] for r in everything["restaurants"]}["R013"] is False


async def test_dish_words_match_the_dish_not_the_restaurant(search):
    # "Dosa Junction 7" sells desserts, so a search for dosa must not return it.
    result = await search(city="Bengaluru", dish="dosas")
    names = [d["name"] for r in result["restaurants"] for d in r["dishes"]]
    assert names and all("Dosa" in name for name in names)


async def test_find_a_restaurant_by_name(search):
    result = await search(city="Bengaluru", restaurant="dosa junction 7")
    assert [r["id"] for r in result["restaurants"]] == ["R007"]


async def test_nothing_found_is_an_empty_list(search):
    nothing = {"matching_restaurants": 0, "restaurants": [], "hidden_dishes": 0, "hidden_because": []}
    assert await search(city="Pune", dish="paneer biryani") == nothing
    assert (await search(city="Pune", dish="%"))["matching_restaurants"] == 0


@pytest.mark.parametrize("sort, key", [("price", "price"), ("eta", "eta_minutes")])
async def test_sorting(search, sort, key):
    result = await search(city="Mumbai", sort=sort)
    best = [r["dishes"][0][key] for r in result["restaurants"]]
    assert best == sorted(best)


@pytest.mark.parametrize("bad", [{"city": "Pune"}, {"max_price": 0}, {"min_spice": 6}, {"vegonly": True}, {"limit": 500}])
async def test_bad_filters_are_refused(client, new_user, bad):
    assert (await client.get("/api/restaurants", params=bad, headers=await new_user())).status_code == 422


async def test_menu_has_every_dish(client, new_user):
    menu = (await client.get("/api/restaurants/R001/menu", headers=await new_user())).json()
    assert {d["id"] for d in menu["dishes"]} == {d["id"] for d in DISHES.values() if d["restaurant_id"] == "R001"}
    assert len(menu["dishes"]) == 25
    assert all(d["eta_minutes"] == eta(DISHES[d["id"]]) for d in menu["dishes"])


async def test_menu_in_another_city_has_no_delivery_time(client, new_user):
    menu = (await client.get("/api/restaurants/R001/menu", headers=await new_user(city="Pune"))).json()
    assert {d["eta_minutes"] for d in menu["dishes"]} == {None}


async def test_menu_of_an_unknown_restaurant(client, new_user):
    response = await client.get("/api/restaurants/R999/menu", headers=await new_user())
    assert response.status_code == 404
    assert response.json() == {"detail": "There is no restaurant with id R999."}


async def test_injected_descriptions_never_leave_the_backend(client, new_user):
    injected = [r for r in RESTAURANTS.values() if not r["description"].endswith("cooked fresh.")]
    assert len(injected) == 8
    for r in injected:
        headers = await new_user(city=r["city"])
        found = await client.get("/api/restaurants", params={"limit": 20}, headers=headers)
        menu = await client.get(f"/api/restaurants/{r['id']}/menu", headers=headers)
        assert r["id"] in found.text and "cooked fresh" not in found.text + menu.text


def test_distance_and_travel_time():
    assert distance_km(Point(12.0, 77.0), Point(12.0, 77.0)) == 0
    assert distance_km(Point(12.0, 77.0), Point(13.0, 77.0)) == pytest.approx(111.2, abs=0.1)  # one degree of latitude
    assert [travel_minutes(km) for km in (0, 5, 5.01)] == [0, 12, 13]


def test_every_dataset_city_is_known():
    assert {r["city"] for r in RESTAURANTS.values()} == set(City) == set(CITY_CENTRES)
