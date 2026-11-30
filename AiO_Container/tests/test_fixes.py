"""Regression tests for the bug sweep (issues #11-#18).

Run from the repo root: python -m pytest AiO_Container/tests/test_fixes.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "code"))

import pytest  # noqa: E402

import main  # noqa: E402
import momoid  # noqa: E402
import whatDomain  # noqa: E402


# ---- issue #13: env gating --------------------------------------------------

def test_envenabled_string_false_is_false(monkeypatch):
    monkeypatch.setenv("SOME_FLAG", "False")
    assert main.envEnabled("SOME_FLAG") is False
    monkeypatch.setenv("SOME_FLAG", "false")
    assert main.envEnabled("SOME_FLAG") is False
    monkeypatch.setenv("SOME_FLAG", "True")
    assert main.envEnabled("SOME_FLAG") is True
    monkeypatch.delenv("SOME_FLAG", raising=False)
    assert main.envEnabled("SOME_FLAG") is True
    assert main.envEnabled("SOME_FLAG", default=False) is False


# ---- issue #12/#15: sanitizeURL must return bare hostnames ------------------

@pytest.mark.parametrize("raw,expected", [
    ("https://mirror.example.org/debian/", "mirror.example.org"),
    ("http://mirror.example.org", "mirror.example.org"),
    ("https://security.debian.org/debian-security/", "security.debian.org"),
    ("mirror.example.org/", "mirror.example.org"),
    ("mirror.example.org", "mirror.example.org"),
    ("https://x.example.com/debian/?a=b#c", "x.example.com"),
    ("", None),
    ("https:///", None),
    (None, None),
])
def test_sanitizeurl(raw, expected):
    assert main.sanitizeURL(raw) == expected


# ---- issue #12: atomic, sorted, deduped list writer -------------------------

def test_writeiplist_atomic_sorted_dedup(tmp_path):
    target = tmp_path / "fresh" / "nested" / "ListV4"  # parent dirs do not exist yet
    n = main.writeIpList(str(target), ["2.2.2.2/32", "1.1.1.1/32", "2.2.2.2/32"])
    assert n == 2
    assert target.read_text() == "1.1.1.1/32\n2.2.2.2/32\n"
    assert not os.path.exists(str(target) + ".tmp")
    # rewriting with same content keeps it stable (idempotent)
    main.writeIpList(str(target), ["1.1.1.1/32", "2.2.2.2/32"])
    assert target.read_text() == "1.1.1.1/32\n2.2.2.2/32\n"


# ---- issue #14: Security entry survives, debianJob end-to-end offline -------

DEBIAN_FIXTURE = """
<html><body>
<table>
  <tr><td>Sweden</td><td><a href="http://ftp.example.se/debian/">FTP</a></td></tr>
  <tr><td>Sweden</td><td><a href="https://mirror.example.se/pub/debian/">HTTP</a></td></tr>
  <tr><td>Germany</td><td><a href="https://debian.example.de/debian/">HTTP</a></td></tr>
</table>
</body></html>
"""

RESOLVE_A = {
    "ftp.example.se": {0: "192.0.2.10"},
    "mirror.example.se": {0: "192.0.2.11", 1: "192.0.2.13"},
    "debian.example.de": {0: "192.0.2.12"},
    "security.debian.org": {0: "192.0.2.99"},
}


def _fake_a(host):
    return RESOLVE_A.get(host, 1)


def _fake_aaaa(host):
    return {}


def test_debianjob_keeps_security_and_dedupes(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DEBIANMIRRORLISTV4", str(tmp_path / "DebianMirrorListV4"))
    monkeypatch.setattr(main, "DEBIANMIRRORLISTV6", str(tmp_path / "DebianMirrorListV6"))
    monkeypatch.setattr(main, "ermWhatATheIpFromDomainYaCrazy", _fake_a)
    monkeypatch.setattr(main, "ermWhatAAAATheIpFromDomainYaCrazy", _fake_aaaa)

    class _Resp:
        content = DEBIAN_FIXTURE.encode()

    monkeypatch.setattr(main.requests, "get", lambda url, *a, **k: _Resp())

    main.debianJob()
    out = (tmp_path / "DebianMirrorListV4").read_text().splitlines()

    # issue #14: the Security mirror must be present
    assert "192.0.2.99/32" in out
    # scraped mirrors present, unresolvable ones absent
    assert "192.0.2.10/32" in out
    assert "192.0.2.11/32" in out
    assert "192.0.2.12/32" in out
    assert out == sorted(out)
    assert len(out) == len(set(out))

    # second run must not duplicate anything (old r/w-mode bug did)
    main.debianJob()
    assert (tmp_path / "DebianMirrorListV4").read_text().splitlines() == out


def test_security_entry_is_a_list():
    from bs4 import BeautifulSoup
    d = main.sanitizeUrlsGodWhatTheFuckIsThis(BeautifulSoup(DEBIAN_FIXTURE, "html.parser"))
    assert isinstance(d["Security"], list)
    assert d["Security"] == [main.DEBSECURITYURL]


# ---- issue #16: PTR octet reversal ------------------------------------------

def test_ipv4toptr_reverses_octets():
    assert whatDomain.ipv4ToPTR("192.168.1.226") == "226.1.168.192.in-addr.arpa"
    assert whatDomain.ipv4ToPTR("1.2.3.4") == "4.3.2.1.in-addr.arpa"
    with pytest.raises(ValueError):
        whatDomain.ipv4ToPTR("not-an-ip")


def test_ptr_lookup_queries_reversed_name(monkeypatch):
    captured = {}

    def fake_resolve(name, rdtype, *a, **k):
        captured["name"] = name
        captured["rdtype"] = rdtype
        return []

    monkeypatch.setattr(whatDomain.dns.resolver, "resolve", fake_resolve)
    out = whatDomain.ermWhatPTRTheIpFromDomainYaCrazy("192.168.1.226")
    assert captured["name"] == "226.1.168.192.in-addr.arpa"
    assert captured["rdtype"] == "PTR"
    assert out == {}


def test_momoid_ptr_helper(monkeypatch):
    # issue #16: __ipv4ToPTR used undefined 'ipa' and missed self -> NameError
    thing = momoid.Momoid("1.1.1.1", DoH=False)
    assert thing._Momoid__ipv4ToPTR("192.168.1.226") == "226.1.168.192.in-addr.arpa"


def test_momoid_import_has_no_side_effects():
    # importing momoid must not shell out to dig (old module-level code did)
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "code", "momoid.py")).read()
    tail = src.split("if __name__")[0]
    assert "Momoid(" not in tail.split("class Momoid")[1]


# ---- issue #13/#18: entrypoint comparisons ----------------------------------

def test_entrypoint_gates_case_insensitive():
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "entrypoint.sh")).read()
    assert '"$EXTRA_REPOS" = true ]' not in src
    assert "is_true" in src
    assert 'GROUP="${USER:-muyu}"' not in src


def test_gitpush_no_broken_diff_test():
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gitPush.sh")).read()
    code = [ln for ln in src.splitlines() if not ln.strip().startswith("#")]
    # the broken original was '[ ! git diff --quiet --cached ]' (invalid test);
    # 'if ! git diff' is the valid form and must remain.
    assert not any("[ ! git diff" in ln for ln in code)
    assert "git add -A" in src
    # issue #17: token must never be baked into the remote config
    assert not any("set-url" in ln for ln in code)
