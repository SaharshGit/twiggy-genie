from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from twiggy.db.models import AccessToken, User

ASHA = {"email": "asha@example.com", "password": "correct horse"}


def bearer(response) -> dict[str, str]:
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def test_sign_up_then_finish_the_profile_then_search(client):
    signed_up = await client.post("/api/auth/signup", json=ASHA)
    assert signed_up.status_code == 201
    me = bearer(signed_up)
    profile = (await client.get("/api/profile", headers=me)).json()
    assert profile["allergens"] is None  # not answered, which isn't the same as "no allergies"
    assert profile["missing"] == ["city", "diet", "allergens", "address"]

    refused = await client.get("/api/restaurants", headers=me)
    assert refused.status_code == 409
    assert refused.json()["detail"] == "Please finish your Twiggy profile first. Missing: city, diet, allergens."

    await client.patch("/api/profile", json={"city": "Pune", "diet": "veg"}, headers=me)
    assert (await client.get("/api/restaurants/R001/menu", headers=me)).status_code == 409  # allergens still missing
    updated = await client.patch("/api/profile", json={"allergens": []}, headers=me)
    assert updated.json()["missing"] == ["address"]
    found = await client.get("/api/restaurants", headers=me)
    assert {r["city"] for r in found.json()["restaurants"]} == {"Pune"}


async def test_log_in_and_out(client):
    first = bearer(await client.post("/api/auth/signup", json=ASHA))
    second = bearer(await client.post("/api/auth/login", json={**ASHA, "email": " ASHA@Example.com "}))
    assert (await client.post("/api/auth/logout", headers=second)).status_code == 204
    assert (await client.get("/api/profile", headers=second)).status_code == 401
    assert (await client.get("/api/profile", headers=first)).status_code == 200  # other devices stay logged in


async def test_a_token_for_claude_and_disconnecting_it(client, new_user):
    async def works(headers) -> bool:
        return (await client.get("/api/profile", headers=headers)).status_code == 200

    here = bearer(await client.post("/api/auth/signup", json=ASHA))
    someone_else = await new_user()
    made = await client.post("/api/auth/tokens", headers=here)
    claude = bearer(made)
    assert made.status_code == 201 and claude != here
    assert (await client.get("/api/profile", headers=claude)).json()["email"] == ASHA["email"]

    assert (await client.delete("/api/auth/tokens", headers=here)).status_code == 204
    assert [await works(headers) for headers in (here, claude, someone_else)] == [True, False, True]

    # Logging out of the website leaves the assistant connected.
    claude = bearer(await client.post("/api/auth/tokens", headers=here))
    await client.post("/api/auth/logout", headers=here)
    assert [await works(headers) for headers in (here, claude)] == [False, True]
    for method in ("POST", "DELETE"):
        assert (await client.request(method, "/api/auth/tokens")).status_code == 401


async def test_wrong_password_and_unknown_email_look_the_same(client):
    await client.post("/api/auth/signup", json=ASHA)
    wrong = await client.post("/api/auth/login", json={**ASHA, "password": "wrong horse"})
    unknown = await client.post("/api/auth/login", json={**ASHA, "email": "nobody@example.com"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_one_account_per_email(client):
    await client.post("/api/auth/signup", json=ASHA)
    again = await client.post("/api/auth/signup", json={**ASHA, "email": "Asha@example.com"})
    assert again.status_code == 409


@pytest.mark.parametrize("bad", [{"email": "asha"}, {"password": "short"}])
async def test_bad_sign_ups_are_refused(client, bad):
    response = await client.post("/api/auth/signup", json={**ASHA, **bad})
    assert response.status_code == 422


async def test_passwords_and_tokens_are_never_stored_as_they_are(client, db):
    token = (await client.post("/api/auth/signup", json=ASHA)).json()["token"]
    user = await db.scalar(select(User).where(User.email == ASHA["email"]))
    assert user.password_hash.startswith("$argon2id$")
    saved = await db.scalar(select(AccessToken).where(AccessToken.user_id == user.id))
    assert token not in saved.token_hash


@pytest.mark.parametrize("path", ["/api/profile", "/api/restaurants", "/api/restaurants/R001/menu"])
async def test_private_pages_need_a_valid_token(client, db, new_user, path):
    assert (await client.get(path)).status_code == 401
    assert (await client.get(path, headers={"Authorization": "Bearer tw_made_up"})).status_code == 401
    me = await new_user()
    assert (await client.get(path, headers=me)).status_code == 200
    await db.execute(update(AccessToken).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
    assert (await client.get(path, headers=me)).status_code == 401


async def test_eval_token_makes_a_new_ready_user_each_time(client, new_user):
    profile = {"diet": "jain", "allergens": ["peanut"], "city": "Mumbai", "budget": 500}
    one, two = await new_user(**profile), await new_user(**profile)
    await client.patch("/api/profile", json={"diet": "nonveg"}, headers=one)
    saved = (await client.get("/api/profile", headers=two)).json()  # changing one user leaves the other alone
    assert {key: saved[key] for key in profile} == profile
    assert saved["missing"] == []


@pytest.mark.parametrize("said, understood", [
    (["Peanuts"], ["peanut"]),
    (["Tree Nuts", "tree-nut"], ["tree_nut"]),
    (["nuts"], ["peanut", "tree_nut"]),
    (["milk", "Eggs", "SOYA"], ["dairy", "egg", "soy"]),
])
async def test_other_words_for_allergens(client, new_user, said, understood):
    profile = await client.get("/api/profile", headers=await new_user(allergens=said, city="mumbai", diet="Veg"))
    assert profile.json()["allergens"] == understood


async def test_an_unknown_allergen_is_an_error_not_ignored(client):
    body = {"diet": "veg", "allergens": ["peanut", "kiwi"], "city": "Pune"}
    assert (await client.post("/api/eval/token", json=body)).status_code == 422


async def test_profile_changes(client, new_user):
    me = await new_user(budget=500)
    assert (await client.patch("/api/profile", json={"budget": None}, headers=me)).json()["budget"] is None
    for bad in ({"allergens": None}, {"diet": None}, {"address": "   "}, {"budget": 0}, {"city": "Paris"}, {"x": 1}):
        assert (await client.patch("/api/profile", json=bad, headers=me)).status_code == 422, bad
