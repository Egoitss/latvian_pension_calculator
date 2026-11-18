#!/usr/bin/env python3
"""Refresh the saved copy of oats.lv's site-chrome.json.

The app reads the live file from oats.lv and falls back to the copy in
`site_data/site-chrome.json` when oats.lv cannot be reached. Run
this after the site's menu, socials or company line change, so the
fallback stays close to the live file. It refuses a file the app could
not print.

Usage: save_site_chrome.py [SOURCE]
SOURCE is a local file (for example the site's dist/site-chrome.json)
or nothing, which fetches https://oats.lv/site-chrome.json.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import site_chrome  # noqa: E402


def read_source(argv: list) -> bytes:
    """The raw file: from the path in `argv`, else from oats.lv."""
    if argv:
        return Path(argv[0]).read_bytes()
    return site_chrome._fetch(site_chrome.URL)


def main(argv: list) -> int:
    """Validate the source and write it over the saved copy."""
    data = json.loads(read_source(argv))
    if not site_chrome.valid(data):
        print("refused: not a site-chrome file this app can print")
        return 1
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    site_chrome.SAVED_COPY.write_text(text, "utf-8")
    print(f"saved {site_chrome.SAVED_COPY}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
