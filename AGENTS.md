# AGENTS.md — Debain-repos

Read this before touching anything in this repo. Sections are dated; facts were
verified live at the date shown.

**Headline (2026-11-30):** the broken AiO pipeline was repaired and a working
Gitea Actions CI/CD was added; both landed on `main` (PR #19 fixes, merge
`6d99919`; this file, PR #10). Issues #11–#18 track each fix. `main` is now
the fixed state — the dated sections below are kept as a landmine register of
the old broken state — do not regress them. Outstanding owner-side item:
rotation of the pre-fix hardcoded tokens (still in git history). Repo secret
`PACKAGE_TOKEN` is set and image publishing works (see CI/CD).

## What this project is

Generates lists of IP addresses of Debian (and friends) package repositories so the
owner's router/firewall can route or redirect traffic to those hosts (historically
OPNsense, **currently migrating to VyOS** — see "VyOS migration").

Pipeline: scrape official mirror directory pages → resolve hostnames to IPs →
write plain-text CIDR files (one `1.2.3.4/32` per line) → commit+push them to a
separate Gitea repo `YuruC3/Repo-IP-lists` which is what the firewall consumes.

Sources scraped: Debian mirror list (https://www.debian.org/mirror/list, filtered to
Europe/America countries), Debian security, Proxmox, Docker + NVIDIA container repos,
OPNsense mirror list (https://opnsense.org/download/), and a user-maintained custom URL
list. IPv4 and IPv6 lists are kept separate.

The repo name "Debain-repos" is misspelled on purpose-of-accident; it is the real name
on Gitea (`tea.shupogaki.org/YuruC3/Debain-repos`). Do not "fix" it.

## Layout — three generators + one legacy consumer

There are three independent container implementations of the same idea (each builds
its own image and runs cron internally). `AiO_Container/` is the current one being
revamped.

| Dir | What | Output files written |
|---|---|---|
| `AiO_Container/` | All-in-one: one `main.py` runs all jobs (custom, proxmox, docker, debian, opnsense) | `DebianMirrorListV4/V6`, `ProxmoxMirrorListV4/V6`, `DockerMirrorListV4/V6`, `OPNsenseMirrorListV4/V6`, `CustomMirrorListV4/V6` under `Repo-IP-lists/` |
| `docker/` | Older split version: one file per source (`mainDebian.py`, `mainSecurity.py`, `mainDocker.py`, `mainCustom.py`); one list per selected country | `Repo-IP-lists/<Country>` + `Security`, `DockerRepos`, `Custom` |
| `customList/` | Minimal standalone custom-URL-list updater | `customListNv4` / `customListNv6` |
| `opnsense/` | **Legacy.** Scrapes OPNsense mirrors and pushes them into a live OPNsense box via its API as firewall *aliases* (JSON). Only relevant to OPNsense; superseded by AiO for generation. |

Root-level `MirrorListV4`, `MirrorListV6`, `MirrorListOPNSenseV4/V6`,
`OPNsense_aliases.json` are committed **historical output samples**, not inputs.

### AiO_Container details

- `code/main.py` — all jobs. Env gates: `EXTRA_REPOS`, `PROXMOX_REPOS`, `DOCKER_REPOS`,
  `DEBIAN_REPOS`, `OPNSENSE_REPOS`; custom list from `REPOFILE`
  (default `/etc/debmirror/customRepoList.list`).
- `code/whatDomain.py` — dnspython A/AAAA/PTR resolvers. On DNS failure returns `int`
  (error code); callers do `dict.items()` inside `try: except AttributeError` to absorb it.
- `code/momoid.py` — WIP `dig`-based resolver class (plain/DoH; DoT = `+tls @1.1.1.1`,
  installed via `apk add bind-tools`). **Not wired into main.py yet.** Import-time side
  effects and the `__ipv4ToPTR` NameError were fixed (PR #19; test code guarded by
  `if __name__ == "__main__"`); importing it is now safe.
- `entrypoint.sh` — clones `THE_REPO` (Repo-IP-lists) to `/etc/debmirror/Repo-IP-lists`
  (clones, or inits in place if the dir is non-empty), symlinks per-source files, installs
  crontab (`MAIN_CODE_CRON`, `GIT_PUSH_CRON`), execs CMD. Boolean envs parsed
  case-insensitively via `is_true()`.
- `gitPush.sh` — cron'd: in the cloned Repo-IP-lists, pull --rebase, commit, push using a
  **one-shot tokenized URL on the push command line**; the token is never
  persisted into `.git/config`. Requires `GITEA_TOKEN` env.
- `tests/` — `test_fixes.py` (pytest regression suite pinning every landmine
  below), `gitpush_sandbox.sh` (throwaway-repo E2E of gitPush incl. in-place init),
  `live_smoke.py` (real scrape+resolve smoke against live pages). All wired into CI.
- Image: alpine + venv at `/etc/debmirror/venv`; `tini` as PID1, cron in background.
  `PUID/PGID` scaffolding exists but user-creation and the `USER` line are commented out
  (runs as root for now).
- Secrets: tracked files must contain **no tokens**. `.env` is gitignored; `.env.example`
  documents `GITEA_TOKEN`. Compose files read `GITEA_TOKEN` from the environment.

## Data flow (AiO, the live path)

```
scrape (requests+bs4) → resolve (whatDomain/dnspython) → write
/etc/debmirror/Repo-IP-lists/<Source>MirrorListV4|V6  (CIDR lines: x.x.x.x/32, y::1/128)
→ gitPush.sh (cron) → push to Gitea YuruC3/Repo-IP-lists
→ consumed by router firewall groups (was OPNsense, becoming VyOS).
```

## Baseline state of `main` (probed 2026-11-29)

Everything below held for `main` before PR #19 (merged); the first three bullets
are now fixed. The pipeline was **not producing output**, but not because scraping
died. Live probes:

- debian.org/mirror/list still parses with the current selectors: 36 target countries,
  278 mirror URLs. opnsense.org/download still has `div.download_section` × 27.
  dnspython A/AAAA resolution works from this network.
- `YuruC3/Repo-IP-lists` exists but **has no commits** (contents API → 404 "object does
  not exist [id: refs/heads/main]", commits API → 409 = empty repo). Every job in
  `main.py` does `open(..., "r")` on these files first → `FileNotFoundError` → crash on
  the very first run. This alone kills the deployed container.
- HEAD's `requirements.txt` installs `nslookup` but `code/whatDomain.py` imports
  `dns.resolver` (dnspython) → **ModuleNotFoundError at import**. The dnspython line is
  only present commented-out (`dnspython[doh]`) in the uncommitted WIP.
- HEAD's `AiO_Container/docker-compose.yml` references image
  `tea.shupogaki.org/yuruc3/debianrepolist:v0.4.1` and mounts `./customRepoList.list`,
  which does not exist in the repo → docker creates a *directory* there → `IsADirectoryError`.

### Known bugs / landmines (all read in code, not hypothetical)

**Status 2026-11-30 (merged):** #1–#5, #7, #8 are fixed on `main` via PR #19
(issues #11–#16); each is pinned by `tests/test_fixes.py`, so CI catches any
regression. #6 is a fact of life, not a bug. #9 still open (stale copy, never
installed in AiO). #10 left in place as-is. #11 mitigated (tracked tokens
deleted, `.env` gitignored) — **the old tokens are still in
git history; rotation is still owed**.

1. `gitPush.sh` stages `MirrorListV4 MirrorListV6 OPNS_MirrorListV4 OPNS_MirrorListV6` —
   those names were used by an older generator; the current `main.py` writes
   `DebianMirrorListV4` etc. Even with a working run, nothing would ever be committed.
2. `if [ ! $(git diff --quiet --cached) ]` in `gitPush.sh` is a broken condition
   (empty stdout → `[ ! ]` → always true); use `git diff --cached --quiet && echo none || ...`.
3. Same-file read+write pattern in `main.py` (`open(F,'r')` + `open(F,'w')` in one `with`):
   the `'w'` truncates immediately, so the `url not in fR` dedupe check is always true —
   it never dedupes, and it crashes when the file doesn't exist. Duplicates accumulate
   (the debian list itself repeats each mirror 2-3×).
4. Env gates like `os.getenv("DOCKER_REPOS", True)` are truthy even for the string
   `"False"`. Currently only unset/empty disables a job.
5. Debian `Security` handling: `outMirrorDict.update({"Security": DEBSECURITYURL})` then
   `if key in target_countries` — "Security" isn't in `target_countries`, so the security
   entry is silently dropped. (Also the value is a str, not a list, unlike the others.)
6. `deb.debian.org`/`security.debian.org` resolve to Fastly anycast — those IPs churn by
   geography and are useless to pin. Country mirrors are the stable signal.
7. `main.py` reuses loop variable `key` inside the `for key, ip in ip4Dict.items()` loops,
   clobbering the outer country key.
8. `momoid.py` (`AiO_Container/code/momoid.py`) is scratch: import-time side effects, a
   `NameError` in `__ipv4ToPTR` (`ipa`), and `recordPTR` doesn't invert the IP. Fix before use.
9. `AiO_Container/cron-jobs` is a stale copy of the `docker/` one: it schedules
   `mainOPNsense.py`/`mainDocker.py`, which only exist in the `docker/` layout — the AiO
   image has a single `main.py`. (In AiO it is never installed anyway; the crontab lines
   are commented in its Dockerfile.) The `docker/` variant also hard-codes paths like
   `Repo-IP-lists/Switzerland`.
10. `.gitea/workflows/builddockerImage.yaml` is an unmodified GitHub Actions template
    (`on: release`, GitHub-only auth action, wrong dockerfile path `./../../docker/Dockerfile`).
    It has never produced the published image.
11. Old compose/env files under `docker/` and `customList/` contain **committed Gitea
    tokens** from earlier iterations. If this repo is ever public-visible, those tokens
    must be considered leaked and rotated. Never print token values in logs or PRs.

### Uncommitted local WIP (as of 2026-11-29)

`git status` shows edits not yet on any branch: entrypoint rework (cron via
`MAIN_CODE_CRON`/`GIT_PUSH_CRON`), compose switching from image to `build: ./`, momoid
DoH toggle, commented `dnspython[doh]` dep, untracked `code/customRepoList.list`.
Check `git status` before editing — someone (the owner) has work in flight here.

## CI/CD — Gitea Actions (live on `main`, since 2026-11-30)

- `ci.yml` (on PR + push): `sh -n` syntax checks → venv + `requirements.txt` →
  import checks → `pytest AiO_Container/tests/test_fixes.py` →
  `gitpush_sandbox.sh` (throwaway-repo E2E of gitPush) → `live_smoke.py`
  (scrape+resolve against live pages) → secret scan. Green on `main` at
  merge `6d99919`.
- `publish.yml` (push to `main`, paths `AiO_Container/**` + itself): builds
  `AiO_Container/Dockerfile` with **Kaniko** (`runs-on: kaniko`) and pushes
  `tea.shupogaki.org/yuruc3/debianrepochecker:latest` + `:<sha12>`.
  Runners are k8s job-pods with **no Docker daemon** — never add `docker build`.
  Kaniko v1.23.2 gotcha: context must be
  `--context=git://tea.shupogaki.org/YuruC3/Debain-repos.git#<sha>` with
  `--context-sub-path=AiO_Container` (`git+https://…` form is rejected).
  Full build validated on-cluster (EXIT=0) as of 2026-11-30.
- **Publishing is live:** repo secret `PACKAGE_TOKEN` (access token with
  `write:package` scope, name it exactly that) was added 2026-11-30 and the
  first push to `main` published `debianrepochecker:latest` + `:6d99919f3b65`
  (verified in the registry). Gotcha: the built-in workflow token and the
  Alice bot token are both rejected by the registry (`401 reqPackageAccess`) —
  a dedicated `PACKAGE_TOKEN` is the only thing that works. Without the secret
  the workflow deliberately fails on `main`; on other branches it builds
  `--no-push` as a dry-run.
- Registry is enabled at `https://tea.shupogaki.org/v2/`; image names must be
  lowercase.

## VyOS migration (the actual current goal)

The consumer moved from OPNsense to VyOS. VyOS takes IP sets as firewall **groups**
(`address-group` for IPv4, `ipv6-address-group`), entries are CIDR notation — one per
line, e.g.:

```
1.2.3.4/32
5.6.7.8/32
```

Which the existing output format already matches. What changes:

- The output repo should hold plain CIDR-line files (as it does); a VyOS-side load
  script would do: `set firewall group address-group DEBIAN-MIRRORS address <line>` per line
  (via `set` commands, config sync, or `firewall group` XML in `/opt/vyatta/etc/config`).
- The OPNsense-specific parts (`opnsense/main.py` pushing aliases to the OPNsense API,
  `OPNsense_aliases.json`) become obsolete for consumption; keep the OPNsense *mirror list
  scraping* (it's still a package source) but drop the aliases JSON.
- Keep IPv4/IPv6 separate — VyOS address-groups reject the other family.

## Conventions

- Commented-out code blocks everywhere are the owner's working style ("WIP"). Don't mass-delete.
- Test scraping changes against the live pages before committing; the parsers are thin
  wrappers over `requests`+`bs4` and are the part that silently rots when upstream HTML changes.
- Output repo (`Repo-IP-lists`) is separate from this one; never commit generated lists here
  except as deliberate samples.
- If you fix something, prefer fixing the AiO path; `docker/` and `customList/` are older iterations kept for reference.
- Boolean envs parse via `envEnabled()` (Python) / `is_true()` (shell) — never bare truthiness
  on `getenv`; the image sets some values uppercase (`FALSE`).
- Never let a token land in tracked files, git remotes, or `.git/config`; push with a one-shot
  URL on the command line. The CI secret scan enforces this.
- Run `AiO_Container/tests/` (pytest + `gitpush_sandbox.sh`) before pushing; CI is the
  regression gate for every landmine above.
