"""The web app's files. A small made-up build is used, so these tests don't need Node.js."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from twiggy.main import app as real_app
from twiggy.web import PAGES, add_web_app


@pytest.fixture
def web(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>Twiggy Genie</title>")
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log(1)")
    app = FastAPI()
    add_web_app(app, tmp_path)
    return TestClient(app)


@pytest.mark.parametrize("path", PAGES)
def test_every_page_gets_the_web_app_and_checks_for_a_newer_one(web, path):
    response = web.get(path)
    assert response.status_code == 200
    assert "Twiggy Genie" in response.text
    assert response.headers["cache-control"] == "no-cache"


def test_built_files_may_be_kept_but_a_missing_one_may_not(web):
    assert "immutable" in web.get("/assets/index-abc123.js").headers["cache-control"]
    missing = web.get("/assets/old.js")
    assert missing.status_code == 404
    assert "cache-control" not in missing.headers


def test_the_app_starts_without_a_build(tmp_path):
    app = FastAPI()
    add_web_app(app, tmp_path)
    assert TestClient(app).get("/").status_code == 404


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/api/nope"),
    ("GET", "/.well-known/oauth-protected-resource"),
    ("GET", "/.well-known/oauth-authorization-server"),
    ("POST", "/register"),
])
def test_unknown_addresses_are_still_a_plain_404(method, path):
    """MCP clients try some of these while connecting. A web page in reply would confuse them."""
    response = TestClient(real_app).request(method, path)
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
