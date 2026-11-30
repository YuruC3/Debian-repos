# type: ignore
# This file is part of the Debain-repos project (https://tea.shupogaki.org/YuruC3/Debain-repos).
#
# Bug sweep 2026-11-30 (issues #12, #13, #14):
#  - a file was never opened "r" + "w" at the same time again: "w" truncates
#    the file at open, which made the "url not in fR" dedupe always true and
#    crashed with FileNotFoundError on a fresh/empty Repo-IP-lists. Lists are
#    now built in memory and written atomically, sorted and deduped.
#  - env gates treated the string "False" as truthy (os.getenv(name, True));
#    see envEnabled().
#  - the Security mirror entry was stored as a bare str (so a for-loop would
#    iterate it char-by-char) and was then filtered out again because
#    "Security" was not in target_countries. It is now a list and survives.
#  - a missing customRepoList.list used to exit(2), killing ALL jobs; it now
#    warns and skips custom URLs only.
#  - sanitizeURL left a trailing "/" (and worse) on many inputs, making
#    dns.resolver skip valid mirrors.

import os
import requests
from bs4 import BeautifulSoup
from typing import Optional
from whatDomain import *


def envEnabled(name: str, default: bool = True) -> bool:
    """Issue #13: os.getenv(name, True) returns the *string* "False" from
    the Docker/compose env, which is truthy in Python. Compare explicitly."""
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


# Debian
DEBMIRRORURL = str(os.getenv("DEBMIRRORURL", "https://www.debian.org/mirror/list"))
DEBSECURITYURL = str(os.getenv("DEBSECURITYURL", "https://security.debian.org/debian-security/"))
DEBIANMIRRORLISTV4 = "/etc/debmirror/Repo-IP-lists/DebianMirrorListV4"
DEBIANMIRRORLISTV6 = "/etc/debmirror/Repo-IP-lists/DebianMirrorListV6"

target_countries = set([
    # Europe
    "Austria", "Belgium", "Bulgaria", "Croatia", "Czech Republic", "Denmark",
    "Estonia", "Finland", "France", "Germany", "Greece", "Hungary", "Iceland",
    "Ireland", "Italy", "Latvia", "Lithuania", "Netherlands", "Norway", "Poland",
    "Portugal", "Romania", "Slovakia", "Slovenia", "Spain", "Sweden", "Switzerland",
    "United Kingdom", "Moldova",
    # America
    "Argentina", "Brazil", "Canada", "Chile", "Colombia", "Costa Rica", "Ecuador",
    "Mexico", "Peru", "United States", "Uruguay", "Venezuela"  #,
    # Others
    # "Security", "Extras"
])


# Proxmox
PROXURL = ["http://download.proxmox.com/debian/", "https://enterprise.proxmox.com/debian/pve/",]
PROXMOXMIRRORLISTV4 = "/etc/debmirror/Repo-IP-lists/ProxmoxMirrorListV4"
PROXMOXMIRRORLISTV6 = "/etc/debmirror/Repo-IP-lists/ProxmoxMirrorListV6"


# Docker
DOCKERURLS = ["https://download.docker.com/linux/debian/",
            "https://nvidia.github.io/libnvidia-container/stable/deb/",
            "https://nvidia.github.io/libnvidia-container/experimental/deb/"]
DOCKERMIRRORLISTV4 = "/etc/debmirror/Repo-IP-lists/DockerMirrorListV4"
DOCKERMIRRORLISTV6 = "/etc/debmirror/Repo-IP-lists/DockerMirrorListV6"


# OPNsense
OPNSNSMIRRORURL = str(os.getenv("OPNSNSMIRRORURL", "https://opnsense.org/download/#full-mirror-listing"))
OPNSENSEMIRRORLISTV4 =  "/etc/debmirror/Repo-IP-lists/OPNsenseMirrorListV4"
OPNSENSEMIRRORLISTV6 = "/etc/debmirror/Repo-IP-lists/OPNsenseMirrorListV6"


# Custom
EXTRAURL = []
if envEnabled("EXTRA_REPOS"):
    try:
        with open(os.getenv("REPOFILE", "/etc/debmirror/customRepoList.list"), 'r') as repoListFile:
            for repoUrl in repoListFile:
                repoUrl = repoUrl.strip()
                if repoUrl and not repoUrl.startswith("#"):
                    EXTRAURL.append(repoUrl)
    except FileNotFoundError:
        # Old code did exit(2) here, which killed every other job too.
        print("Custom repo list file not found, skipping custom URLs")

CUSTOMMIRRORLISTV4 = "/etc/debmirror/Repo-IP-lists/CustomMirrorListV4"
CUSTOMMIRRORLISTV6 = "/etc/debmirror/Repo-IP-lists/CustomMirrorListV6"


# Helper
def sanitizeURL(inpurl: str) -> Optional[str]:
    """Return only the hostname of a URL, or None for garbage.

    The old version left a trailing "/" on URLs whose path segment was cut
    (dns.resolver then failed on otherwise valid mirrors) and used `7` as an
    error sentinel, which callers compared against and skipped.
    """
    if not isinstance(inpurl, str):
        return None
    outurl = inpurl.strip()
    lowered = outurl.lower()
    if lowered.startswith("https://"):
        outurl = outurl[len("https://"):]
    elif lowered.startswith("http://"):
        outurl = outurl[len("http://"):]
    elif outurl.startswith("//"):
        return None

    # cut at path/query/fragment, drop any empty remainder
    outurl = outurl.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    outurl = outurl.rstrip("/")
    if not outurl:
        return None
    return outurl


def collectIPs(urls, resolver, suffix: str) -> set:
    """Resolve every URL with `resolver` (A or AAAA from whatDomain) into a
    set of "ip/32"-style strings. Unresolvable mirrors are skipped, like the
    old per-job loops tried to do."""
    ips = set()
    for url in urls:
        host = sanitizeURL(url)
        if host is None:
            continue
        try:
            result = resolver(host)
        except Exception:
            continue
        if isinstance(result, dict):
            ips.update(ip + suffix for ip in result.values())
    return ips


def writeIpList(path: str, ips) -> int:
    """Atomically write the sorted+deduped list, creating parent dirs so a
    fresh (empty) Repo-IP-lists does not crash the run (issue #12)."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    uniq = sorted(set(ips))
    with open(tmp, "w") as f:
        for ip in uniq:
            f.write(ip + "\n")
    os.replace(tmp, path)
    return len(uniq)


# Debian
def sanitizeUrlsGodWhatTheFuckIsThis(SoupInput: BeautifulSoup):

    outMirrorDict = {}
    current_country = None

    # Iterate through all table rows
    for table in SoupInput.find_all("table"):
        for row in table.find_all("tr"):
            # Check for country name in a full-row header (<strong><big>)
            strong = row.find("strong")
            if strong:
                country_name = strong.get_text(strip=True)
                if country_name in target_countries:
                    current_country = country_name
                else:
                    current_country = None
                continue  # move to next row

            # Check for inline country name in first column
            cols = row.find_all("td")
            if len(cols) >= 2:
                possible_country = cols[0].get_text(strip=True)
                link_tag = cols[1].find("a", href=True)
                if possible_country in target_countries:
                    current_country = possible_country
                if current_country and link_tag:
                    url = link_tag['href']
                    if current_country not in outMirrorDict:
                        outMirrorDict[current_country] = []
                    outMirrorDict[current_country].append(url)

    # issue #14: must be a list (callers iterate the value), not a bare str
    outMirrorDict.update({"Security": [DEBSECURITYURL]})

    return outMirrorDict

def debianJob():

    print("\nStarting lookup for Debian")

    payload = requests.get(DEBMIRRORURL)
    LeSoup = BeautifulSoup(payload.content, "html.parser")

    LeMirrorDict = sanitizeUrlsGodWhatTheFuckIsThis(LeSoup)

    # issue #14: keep the Security entry even though it is not a country
    wanted = target_countries | {"Security"}
    urls = [u for country, u_list in LeMirrorDict.items() if country in wanted for u in u_list]

    goodV4 = collectIPs(urls, ermWhatATheIpFromDomainYaCrazy, "/32")
    goodV6 = collectIPs(urls, ermWhatAAAATheIpFromDomainYaCrazy, "/128")

    print(f"Debian: {len(goodV4)} IPv4, {len(goodV6)} IPv6 entries")
    writeIpList(DEBIANMIRRORLISTV4, goodV4)
    writeIpList(DEBIANMIRRORLISTV6, goodV6)


# Proxmox
def proxmoxJob():

    print("\nStarting lookup for Proxmox")

    goodV4 = collectIPs(PROXURL, ermWhatATheIpFromDomainYaCrazy, "/32")
    goodV6 = collectIPs(PROXURL, ermWhatAAAATheIpFromDomainYaCrazy, "/128")

    print(f"Proxmox: {len(goodV4)} IPv4, {len(goodV6)} IPv6 entries")
    writeIpList(PROXMOXMIRRORLISTV4, goodV4)
    writeIpList(PROXMOXMIRRORLISTV6, goodV6)


# OPNsense
def opnsenseJob():

    print("\nStarting lookup for OPNSense")

    payload = requests.get(OPNSNSMIRRORURL)
    LeOPNSoup = BeautifulSoup(payload.content, "html.parser")

    urls = []
    for data in LeOPNSoup.find_all('div', class_='download_section'):
        for a in data.find_all('a', href=True):
            urls.append(a['href'])

    goodV4 = collectIPs(urls, ermWhatATheIpFromDomainYaCrazy, "/32")
    goodV6 = collectIPs(urls, ermWhatAAAATheIpFromDomainYaCrazy, "/128")

    print(f"OPNsense: {len(goodV4)} IPv4, {len(goodV6)} IPv6 entries")
    writeIpList(OPNSENSEMIRRORLISTV4, goodV4)
    writeIpList(OPNSENSEMIRRORLISTV6, goodV6)


# Docker
def dockerJob():

    print("\nStarting lookup for Docker")

    goodV4 = collectIPs(DOCKERURLS, ermWhatATheIpFromDomainYaCrazy, "/32")
    goodV6 = collectIPs(DOCKERURLS, ermWhatAAAATheIpFromDomainYaCrazy, "/128")

    print(f"Docker: {len(goodV4)} IPv4, {len(goodV6)} IPv6 entries")
    writeIpList(DOCKERMIRRORLISTV4, goodV4)
    writeIpList(DOCKERMIRRORLISTV6, goodV6)


# Custom
def customLinksJob():

    print("\nStarting lookup for Custom domains")

    if not EXTRAURL:
        print("No custom URLs configured, skipping")
        return

    goodV4 = collectIPs(EXTRAURL, ermWhatATheIpFromDomainYaCrazy, "/32")
    goodV6 = collectIPs(EXTRAURL, ermWhatAAAATheIpFromDomainYaCrazy, "/128")

    print(f"Custom: {len(goodV4)} IPv4, {len(goodV6)} IPv6 entries")
    writeIpList(CUSTOMMIRRORLISTV4, goodV4)
    writeIpList(CUSTOMMIRRORLISTV6, goodV6)


if __name__ == "__main__":

    if envEnabled("EXTRA_REPOS"):
        customLinksJob()

    if envEnabled("PROXMOX_REPOS"):
        proxmoxJob()

    if envEnabled("DOCKER_REPOS"):
        dockerJob()

    if envEnabled("DEBIAN_REPOS"):
        debianJob()

    if envEnabled("OPNSENSE_REPOS"):
        opnsenseJob()
