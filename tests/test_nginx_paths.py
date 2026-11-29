"""nginx (nix/module.nix) passes the app only the paths it serves and answers 404 itself to the
rest. The list is written in Nix, so these read it from there and check it against the app's real
routes and the UI's own files: a route added without updating the module would 404 in production."""

import re
from pathlib import Path

import pytest

from manuscript_discovery.app import create_app
from manuscript_discovery.settings import Settings

ROOT = Path(__file__).parent.parent
MODULE = (ROOT / "nix" / "module.nix").read_text("utf-8")
STATIC = ROOT / "src" / "manuscript_discovery" / "static"

# For whoever runs the host, over the socket: never for the world.
INTERNAL = {"/healthz", "/readyz", "/api/health"}


def nix_strings(text: str) -> list[str]:
    return [s.replace("\\\\", "\\") for s in re.findall(r'"((?:[^"\\]|\\.)*)"', text)]


def module_paths() -> list[str]:
    block = re.search(r"appPaths = \[(.*?)\]\s*\+\+", MODULE, re.DOTALL).group(1)
    static = re.search(
        r"staticFiles = lib\.mkOption \{.*?default = \[(.*?)\];", MODULE, re.DOTALL
    ).group(1)
    own_limits = re.findall(
        r'^\s+"(= /[^"]+)" = \{', MODULE, re.MULTILINE
    )  # /api/preview, /api/render
    return [
        *nix_strings(block),
        *own_limits,
        *(f"= /{name}" for name in nix_strings(static)),
    ]


def passed_to_app(path: str) -> bool:
    """nginx's matching for the module's locations (exact `=` and regex `~`), as written."""
    for rule in module_paths():
        kind, _, pattern = rule.partition(" ")
        if (kind == "=" and path == pattern) or (
            kind == "~" and re.search(pattern, path)
        ):
            return True
    return False


def sample(path: str) -> str:
    for name, value in (
        ("{translation_id}", "eng-kjv2006"),
        ("{key}", "0" * 32),
        ("{page:int}", "1"),
    ):
        path = path.replace(name, value)
    return path


@pytest.fixture
def routes(db_path):
    app = create_app(Settings(db_path=db_path))
    return sorted({sample(r.path) for r in app.routes if getattr(r, "methods", None)})


def test_every_route_the_app_serves_reaches_it_except_the_internal_ones(routes):
    assert (
        "/api/preview" in routes and "/api/translations" in routes
    )  # the sampling found real routes
    for path in routes:
        assert passed_to_app(path) is (path not in INTERNAL), path


def test_the_uis_own_files_and_the_page_itself_reach_the_app():
    assert passed_to_app("/")
    html = (STATIC / "index.html").read_text("utf-8")
    linked = re.findall(r'<link[^>]*\bhref="([^"]+)"', html) + re.findall(
        r'<script[^>]*\bsrc="([^"]+)"', html
    )
    assert linked, "the page links a stylesheet"
    for name in linked:
        assert passed_to_app("/" + name), (
            f"{name} is linked by the page but nginx would 404 it"
        )


@pytest.mark.parametrize(
    "path",
    [
        "/robots.txt", "/.env", "/wp-login.php", "/docs", "/redoc", "/openapi.json", "/static/x",
        "/dist/index.html", "/api", "/api/", "/api/translations/", "/api/translations/a/b",
        "/api/translations/eng-kjv2006/outline/x", "/api/preview/", "/api/preview/" + "0" * 32 + "/1.jpg",
        "/api/preview/" + "0" * 32 + "/1.png/x", "/index.html/", "/styles.css/x", "/Styles.css",
        "/healthz", "/readyz", "/api/health",
    ],
)  # fmt: skip
def test_everything_else_is_not_passed_to_the_app(path):
    assert not passed_to_app(path), path


def test_the_vhost_matches_paths_as_sent_and_ends_in_a_404():
    assert "merge_slashes off;" in MODULE
    assert re.search(r'"/" = \{\s*return = "404";', MODULE), (
        "the catch-all location must be a 404"
    )
