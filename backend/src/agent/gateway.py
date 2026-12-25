"""Remote Streamable HTTP client for Twiggy's existing MCP tools."""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from src.config import MCP_SERVER_URL


class RemoteMCPGateway:
    def __init__(self, url: str = MCP_SERVER_URL):
        self.url = url

    async def _with_client(self, token: str, operation):
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http_client:
            async with streamable_http_client(self.url, http_client=http_client) as (read, write):
                @asynccontextmanager
                async def transport() -> AsyncIterator:
                    yield read, write

                async with Client(transport()) as client:
                    return await operation(client)

    async def list_tools(self, token: str) -> list[Any]:
        return await self._with_client(token, lambda client: client.list_tools())

    async def call_tool(self, token: str, name: str, arguments: dict[str, Any]):
        async def call(client):
            return await client.call_tool(name, arguments)

        return await self._with_client(token, call)
