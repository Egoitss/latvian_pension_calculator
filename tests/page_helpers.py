"""What the tests share: the repo root, and one place for the client
and headers that fetch a page."""
from __future__ import annotations

from pathlib import Path

from app import app

ROOT = Path(__file__).resolve().parent.parent


def get(path: str, encoding: str = "identity", accept: str | None = None):
    """The response for `path`. Uncompressed unless `encoding` asks
    otherwise, so its bytes are the text; `accept` sets an Accept
    header."""
    headers = {"Accept-Encoding": encoding}
    if accept is not None:
        headers["Accept"] = accept
    return app.test_client().get(path, headers=headers)


def page(path: str = "/") -> str:
    """The HTML of `path`, the Latvian home page by default."""
    return get(path).data.decode()
