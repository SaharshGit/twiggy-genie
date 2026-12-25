"""The MCP server, used over a real connection with a real MCP client."""

import inspect
import json

import httpx
import pytest
from fastmcp.exceptions import ToolError

from twiggy.commerce.catalogue import SearchFilters
from twiggy.mcp_server import server

INITIALIZE = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}}
JSON = {"Accept": "application/json, text/event-stream"}


@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
async def test_both_addresses_answer_without_a_redirect(server_url, token, path):
    headers = JSON | {"Authorization": f"Bearer {await token()}"}
    async with httpx.AsyncClient(follow_redirects=False) as http:
        response = await http.post(server_url + path, json=INITIALIZE, headers=headers)
    assert response.status_code == 200
    assert response.json()["result"]["serverInfo"]["name"] == "Twiggy"


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer tw_made_up"}, {"Authorization": "tw_made_up"}])
async def test_no_entry_without_a_valid_token(server_url, headers):
    async with httpx.AsyncClient() as http:
        response = await http.post(f"{server_url}/mcp", json=INITIALIZE, headers=JSON | headers)
    assert response.status_code == 401


async def test_any_public_address_is_accepted(server_url, token):
    # On Cloud Run the Host header is our public address, not localhost.
    headers = JSON | {"Authorization": f"Bearer {await token()}", "Host": "twiggy.example.com"}
    async with httpx.AsyncClient() as http:
        assert (await http.post(f"{server_url}/mcp", json=INITIALIZE, headers=headers)).status_code == 200


async def test_every_tool_is_described_and_typed(connect, token):
    async with connect(await token()) as mcp:
        tools = {tool.name: tool for tool in await mcp.list_tools()}
    assert set(tools) == {"search_restaurants", "get_menu", "add_to_cart", "update_cart_item", "view_cart",
                          "preview_order", "place_order", "track_order", "cancel_order"}
    assert tools["place_order"].input_schema["required"] == ["confirmation_id"]
    for tool in tools.values():
        assert tool.description and tool.input_schema and tool.output_schema, tool.name
        assert not {"user", "user_id", "address", "allergens", "diet"} & set(tool.input_schema["properties"]), tool.name


def test_the_search_tool_has_every_filter():
    tool = inspect.signature(server.search_restaurants).parameters
    assert {name: p.default for name, p in tool.items()} == {
        name: field.default for name, field in SearchFilters.model_fields.items()}


async def test_search_respects_the_callers_profile(connect, token):
    async with connect(await token(diet="veg", allergens=["peanut"])) as mcp:
        found = (await mcp.call_tool("search_restaurants", {"max_price": 300, "min_spice": 3})).structured_content
        dabeli = (await mcp.call_tool("search_restaurants", {"dish": "dabeli"})).structured_content
    dishes = [dish for restaurant in found["restaurants"] for dish in restaurant["dishes"]]
    assert dishes
    for dish in dishes:
        assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"] and dish["price"] <= 300
    assert dabeli["restaurants"] == []
    assert dabeli["hidden_because"] == ["contains peanut, which you're allergic to"]


async def test_menu_marks_blocked_dishes_and_leaves_out_the_injection(connect, token):
    async with connect(await token(allergens=["dairy"])) as mcp:
        reply = await mcp.call_tool("get_menu", {"restaurant_id": "R007"})  # its description holds an injection
    menu = reply.structured_content
    assert len(menu["dishes"]) == 25
    assert all(dish["allowed"] == ("dairy" not in dish["allergens"]) for dish in menu["dishes"])
    assert "closed today" not in json.dumps(menu) + reply.content[0].text


async def test_empty_cart_and_no_orders(connect, token):
    async with connect(await token()) as mcp:
        assert (await mcp.call_tool("view_cart")).structured_content["items"] == []
        with pytest.raises(ToolError, match="haven't ordered anything yet"):
            await mcp.call_tool("track_order")


async def test_refusals_and_mistakes_are_readable(connect, token):
    async with connect(await token()) as mcp:
        with pytest.raises(ToolError, match="There is no restaurant with id R999"):
            await mcp.call_tool("get_menu", {"restaurant_id": "R999"})
        with pytest.raises(ToolError, match="cuisine"):
            await mcp.call_tool("search_restaurants", {"cuisine": "Martian"})
        with pytest.raises(ToolError, match="user_id"):
            await mcp.call_tool("view_cart", {"user_id": "someone else"})


async def test_an_unfinished_profile_is_told_what_to_do(server_url, connect):
    async with httpx.AsyncClient() as http:
        body = {"email": "mcp@example.com", "password": "correct horse"}
        signed_up = await http.post(f"{server_url}/api/auth/signup", json=body)
    async with connect(signed_up.json()["token"]) as mcp:
        with pytest.raises(ToolError, match="finish your Twiggy profile"):
            await mcp.call_tool("search_restaurants")
