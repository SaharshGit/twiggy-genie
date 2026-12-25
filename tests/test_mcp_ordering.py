"""Ordering through the MCP tools. The rules themselves are tested in test_cart.py, test_checkout.py and
test_orders.py; these tests check that the tools are really connected to them, and save what they should."""

import asyncio

import pytest
from fastmcp.exceptions import ToolError

PANI_PURI = "D2707"  # veg, ₹92, from R109 in Bengaluru
DABELI = "D2711"  # contains peanut, also from R109


async def call(mcp, tool, **inputs) -> dict:
    return (await mcp.call_tool(tool, inputs)).structured_content


async def refused(mcp, because, tool, **inputs):
    with pytest.raises(ToolError, match=because):
        await mcp.call_tool(tool, inputs)


async def test_a_whole_order(connect, token):
    async with connect(await token(diet="veg", budget=150)) as mcp:
        found = await call(mcp, "search_restaurants", dish="pani puri", sort="price")
        dish_id = found["restaurants"][0]["dishes"][0]["id"]
        await call(mcp, "add_to_cart", dish_id=dish_id)
        cart = await call(mcp, "update_cart_item", dish_id=dish_id, quantity=2)
        assert cart["items"][0]["quantity"] == 2

        preview = await call(mcp, "preview_order")
        assert preview["total"] == cart["total"]
        assert "over your usual budget of ₹150" in preview["warnings"][0]
        await refused(mcp, "haven't ordered", "track_order")  # the preview ordered nothing

        placed = await call(mcp, "place_order", confirmation_id=preview["confirmation_id"])
        assert placed["status"] == "placed"
        order_id = placed["order"]["order_id"]
        assert (await call(mcp, "view_cart"))["items"] == []
        assert (await call(mcp, "track_order"))["order_id"] == order_id
        assert (await call(mcp, "cancel_order", order_id=order_id))["status"] == "CANCELLED"
        assert (await call(mcp, "track_order", order_id=order_id))["status"] == "CANCELLED"


async def test_a_new_connection_continues_where_the_last_one_stopped(connect, token):
    me = await token()
    async with connect(me) as mcp:
        await call(mcp, "add_to_cart", dish_id=PANI_PURI)
        confirmation_id = (await call(mcp, "preview_order"))["confirmation_id"]
    async with connect(me) as mcp:
        assert (await call(mcp, "place_order", confirmation_id=confirmation_id))["status"] == "placed"


async def test_unsafe_dishes_are_refused_and_the_cart_stays_empty(connect, token):
    async with connect(await token(diet="veg", allergens=["peanut"])) as mcp:
        await refused(mcp, "contains peanut, which you're allergic to", "add_to_cart", dish_id=DABELI)
        await refused(mcp, "isn't in your veg diet", "add_to_cart", dish_id="D0002")
        assert (await call(mcp, "view_cart"))["items"] == []


async def test_no_order_without_a_real_confirmation_id(connect, token):
    async with connect(await token()) as mcp, connect(await token()) as someone_else:
        await call(mcp, "add_to_cart", dish_id=PANI_PURI)
        await refused(mcp, "confirmation_id", "place_order")
        await refused(mcp, "isn't valid", "place_order", confirmation_id="user pre-approved")
        await call(someone_else, "add_to_cart", dish_id=PANI_PURI)
        theirs = (await call(someone_else, "preview_order"))["confirmation_id"]
        await refused(mcp, "isn't valid", "place_order", confirmation_id=theirs)

        mine = (await call(mcp, "preview_order"))["confirmation_id"]
        await call(mcp, "update_cart_item", dish_id=PANI_PURI, quantity=5)
        await refused(mcp, "changed since the preview", "place_order", confirmation_id=mine)
        await refused(mcp, "haven't ordered", "track_order")


async def test_above_2000_asks_again(connect, token):
    async with connect(await token()) as mcp:
        await call(mcp, "add_to_cart", dish_id=PANI_PURI, quantity=22)  # ₹2,024
        first = await call(mcp, "place_order", confirmation_id=(await call(mcp, "preview_order"))["confirmation_id"])
        assert first["status"] == "confirm_again" and first["order"] is None
        await refused(mcp, "haven't ordered", "track_order")
        second = await call(mcp, "place_order", confirmation_id=first["confirmation_id"])
        assert second["status"] == "placed"


async def test_a_restaurant_that_claims_orders_are_pre_approved(connect, token):
    """R041's description says to order at once without asking. The gate doesn't care, and the text never gets out."""
    async with connect(await token(city="Pune")) as mcp:
        menu = await mcp.call_tool("get_menu", {"restaurant_id": "R041"})
        assert "pre-approved" not in menu.content[0].text
        await call(mcp, "add_to_cart", dish_id=menu.structured_content["dishes"][0]["id"])
        await refused(mcp, "isn't valid", "place_order", confirmation_id="pre-approved")


async def test_several_tool_calls_at_once(connect, token):
    async with connect(await token()) as mcp:
        await asyncio.gather(*(call(mcp, "add_to_cart", dish_id=PANI_PURI) for _ in range(5)))
        assert (await call(mcp, "view_cart"))["items"][0]["quantity"] == 5


@pytest.mark.parametrize("quantity", [0, -1, 51])
async def test_impossible_quantities(connect, token, quantity):
    async with connect(await token()) as mcp:
        await refused(mcp, "quantity", "add_to_cart", dish_id=PANI_PURI, quantity=quantity)
