"""Serves the built web app: plain files that "npm run build" puts in frontend/dist.

Only the pages listed here answer. A "send the page for anything unknown" rule would also catch the addresses that MCP
clients try while connecting, such as /.well-known/..., where they need a clear 404.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

DIST = Path(__file__).parent.parent / "frontend" / "dist"
PAGES = ("/", "/login", "/signup", "/guest", "/profile", "/connect")  # the same list as in frontend/src/navigation.tsx


class Assets(StaticFiles):
    """Every build gives a changed file a new name, so browsers may keep these for a year."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def add_web_app(app: FastAPI, dist: Path = DIST) -> None:
    if not (dist / "index.html").is_file():
        return  # not built: the API and the MCP server work without it

    async def page() -> FileResponse:
        # "no-cache" means "check first": after a deployment, nobody is left with an old page.
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    for path in PAGES:
        app.add_api_route(path, page, methods=["GET", "HEAD"], include_in_schema=False)
    app.mount("/assets", Assets(directory=dist / "assets"))
