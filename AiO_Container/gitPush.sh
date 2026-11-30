#!/bin/sh
set -e

# Bug sweep 2026-11-30 (issues #11, #17):
#  - '[ ! git diff --quiet --cached ]' is not a valid test (it always errored
#    and took the "no changes" branch), so a commit was never reachable.
#  - 'git add MirrorListV4 MirrorListV6 OPNS_MirrorListV4 OPNS_MirrorListV6'
#    staged files that main.py never writes (and that do not exist in the
#    repo); now stages everything generated in the list repo.
#  - 'git remote set-url origin <token>@...' persisted the token into
#    .git/config. The token is now only used in the one-shot push URL.
#  - first run against the still-empty Repo-IP-lists died on
#    'checkout main'/'pull'; empty repos are handled explicitly.
#  - su-exec was pointless here: entrypoint.sh already drops privileges, so
#    the cron job runs as $PUID and su-exec (needs root) would have failed
#    under set -e. Removed; identity is set repo-locally because the cron
#    user's HOME is not writable.

: "${GITEA_TOKEN:=6767}"
: "${GITURL:=6767}"
: "${GITREPOPATH:=6767}"
: "${GITURLPROTO:=https}"
: "${TARGET_BRANCH:=main}"

if [ "$GITEA_TOKEN" = "6767" ] || [ "$GITURL" = "6767" ] || [ "$GITREPOPATH" = "6767" ]; then
    echo "[$(date)] GITEA_TOKEN/GITURL/GITREPOPATH not set (see AGENTS.md env contract); aborting." >&2
    exit 1
fi

WORKPTH="${WORKPTH:-/etc/debmirror}"
REPO_DIR="${REPO_DIR:-$WORKPTH/Repo-IP-lists}"
REPO_URL="${REPO_URL:-$GITURLPROTO://$GITURL/$GITREPOPATH}"
PUSH_URL="${PUSH_URL:-$GITURLPROTO://$GITEA_TOKEN@$GITURL/$GITREPOPATH}"

# Clone repo if not exists
if [ ! -d "$REPO_DIR/.git" ]; then
    if [ -d "$REPO_DIR" ] && [ -n "$(ls -A "$REPO_DIR" 2>/dev/null)" ]; then
        # dir already holds generated files (entrypoint clone failed earlier):
        # initialize in place instead of dying on 'clone into non-empty dir'
        echo "[$(date)] $REPO_DIR not empty and not a git repo; initializing in place"
        git init -q "$REPO_DIR"
        git -C "$REPO_DIR" remote add origin "$REPO_URL"
    else
        echo "[$(date)] Cloning repository..."
        git clone "$REPO_URL" "$REPO_DIR"
    fi
fi

cd "$REPO_DIR"

# Abort previous rebase/cherry-pick if stuck
git rebase --abort 2>/dev/null || true
git cherry-pick --abort 2>/dev/null || true

# Commit identity, repo-local (issue #8: HOME of the container user is not writable)
git config user.name "${GIT_AUTHOR_NAME:-UpdateBot}"
git config user.email "${GIT_AUTHOR_EMAIL:-UpdateBot@localhost.local}"

if git rev-parse --verify -q HEAD >/dev/null 2>&1; then
    # Make sure we're on a clean target branch
    git checkout "$TARGET_BRANCH" || git checkout -b "$TARGET_BRANCH" "origin/$TARGET_BRANCH"
    # explicit remote/branch: after a push on a freshly empty repo the local
    # branch has no upstream configured, bare 'git pull' would abort
    git pull --rebase --autostash origin "$TARGET_BRANCH"
else
    # Repo-IP-lists has no commits yet: point HEAD at the target branch so
    # the first commit can be born on it.
    git symbolic-ref HEAD "refs/heads/$TARGET_BRANCH"
fi

# Stage everything the container generated
git add -A

# Only proceed if there are staged changes
if ! git diff --quiet --cached; then
    echo "[$(date)] Committing and pushing changes..."
    git commit -m "Auto-update mirror list on $(date -Iseconds)"
    git push "$PUSH_URL" "HEAD:refs/heads/$TARGET_BRANCH"
    echo "[$(date)] Changes pushed."
else
    echo "[$(date)] No changes to commit or push."
fi
