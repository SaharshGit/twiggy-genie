"""Genie's hands: Twiggy's own MCP server, reached over /mcp with the user's token, like any other assistant would."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastmcp import Client

from twiggy.genie_agent.llm.client import Tool


@dataclass(frozen=True)
class ToolResult:
    ok: bool  # False if the tool refused, for example because of an allergen
    text: str  # what the model reads
    data: dict[str, Any] | None = None  # the same answer as values, for our own code


class Toolbox:
    def __init__(self, mcp: Client, tools: list[Tool]):
        self._mcp = mcp
        self.tools = tools  # in the layout the models expect

    async def run(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        result = await self._mcp.call_tool(name, arguments, raise_on_error=False)
        text = "\n".join(part.text for part in result.content if part.type == "text")
        if result.is_error:
            return ToolResult(ok=False, text=text)
        return ToolResult(ok=True, text=text, data=result.structured_content)


@asynccontextmanager
async def open_toolbox(mcp_url: str, token: str) -> AsyncIterator[Toolbox]:
    async with Client(mcp_url, auth=token, timeout=30) as mcp:
        yield Toolbox(mcp, [
            {"type": "function",
             "function": {"name": tool.name, "description": tool.description, "parameters": tool.input_schema}}
            for tool in await mcp.list_tools()
        ])
