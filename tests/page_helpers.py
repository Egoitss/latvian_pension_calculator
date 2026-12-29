"""How the tests fetch a page: one place for the client and headers."""
from __future__ import annotations

from app import app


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
