"""Live smoke test: scrape the real Debian mirror page and resolve a few
mirror domains for real. Run from the repo root. No credentials needed."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "code"))

import requests
from bs4 import BeautifulSoup

import main
import whatDomain


def main_():
    resp = requests.get(main.DEBMIRRORURL, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.content, "html.parser")
    d = main.sanitizeUrlsGodWhatTheFuckIsThis(soup)

    assert len(d) >= 15, f"only {len(d)} country entries parsed from {main.DEBMIRRORURL}"
    assert "Security" in d, "issue #14 regression: Security entry missing"
    assert isinstance(d["Security"], list) and len(d["Security"]) >= 1, "issue #14 regression: Security must be a list"

    resolved = 0
    checked = 0
    for urls in d.values():
        for u in urls[:2]:
            host = main.sanitizeURL(u)
            if not host:
                continue
            checked += 1
            r = whatDomain.ermWhatATheIpFromDomainYaCrazy(host)
            if isinstance(r, dict) and r:
                resolved += 1
        if checked >= 10:
            break
    assert resolved >= 2, f"only {resolved} real resolutions out of {checked} lookups"
    print(f"live-smoke-ok: {len(d)} entries, {resolved}/{checked} live resolutions")


if __name__ == "__main__":
    main_()
