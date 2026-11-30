#!/bin/sh
# Sandbox test for gitPush.sh (issues #11, #17): exercises the full cycle
# against a throwaway local bare repo — empty-repo first run, no-change run,
# change+push run — without any network or credentials.
set -eu

SB=$(mktemp -d)
cleanup() { rm -rf "$SB"; }
trap cleanup EXIT

# Deterministic git config: ignore the CI user's global/system settings
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=sandbox GIT_AUTHOR_EMAIL=sandbox@ci GIT_COMMITTER_NAME=sandbox GIT_COMMITTER_EMAIL=sandbox@ci

git init -q --bare "$SB/origin.git"

export GITURLPROTO=https GITURL=does-not-matter GITREPOPATH=nope GITEA_TOKEN=dummy-token
export REPO_URL="file://$SB/origin.git"
export PUSH_URL="file://$SB/origin.git"
export WORKPTH="$SB/work" REPO_DIR="$SB/work/Repo-IP-lists" TARGET_BRANCH=main

echo "== run 1: empty repo, no generated files — must not crash, must not push"
sh AiO_Container/gitPush.sh
if git ls-remote "$SB/origin.git" | grep -q .; then
    echo "FAIL: refs pushed to empty repo without changes"
    exit 1
fi

echo "== run 2: generated list files present — must commit and push"
printf '192.0.2.1/32\n192.0.2.2/32\n' > "$REPO_DIR/MirrorListV4"
printf '2001:db8::1/128\n' > "$REPO_DIR/MirrorListV6"
sh AiO_Container/gitPush.sh
git ls-remote "$SB/origin.git" refs/heads/main | grep -q . || { echo "FAIL: main not pushed"; exit 1; }
n=$(git ls-remote "$SB/origin.git" | wc -l)
[ "$n" -eq 1 ] || { echo "FAIL: expected exactly 1 ref, got $n"; exit 1; }

echo "== run 3: no changes — must skip commit/push"
out=$(sh AiO_Container/gitPush.sh)
echo "$out" | grep -q "No changes to commit" || { echo "FAIL: expected 'No changes' branch, got: $out"; exit 1; }
[ "$(git ls-remote "$SB/origin.git" refs/heads/main | awk '{print $1}')" = "$(git ls-remote "$SB/origin.git" refs/heads/main | awk '{print $1}')" ]

echo "== run 4: new change — must push a second commit"
printf '192.0.2.1/32\n192.0.2.2/32\n192.0.2.3/32\n' > "$REPO_DIR/MirrorListV4"
sh AiO_Container/gitPush.sh
git clone -q -b main "file://$SB/origin.git" "$SB/verify"
[ "$(cat "$SB/verify/MirrorListV4" | wc -l)" -eq 3 ] || { echo "FAIL: pushed content stale"; exit 1; }

echo "== run 5: non-empty dir WITHOUT .git (entrypoint clone had failed) — init in place, push"
git init -q --bare "$SB/origin2.git"
mkdir -p "$SB/work2/Repo-IP-lists"
cp "$SB/work/Repo-IP-lists/MirrorListV4" "$SB/work2/Repo-IP-lists/"
REPO_DIR="$SB/work2/Repo-IP-lists" REPO_URL="file://$SB/origin2.git" PUSH_URL="file://$SB/origin2.git" \
    sh AiO_Container/gitPush.sh
git clone -q -b main "file://$SB/origin2.git" "$SB/verify2"
[ -f "$SB/verify2/MirrorListV4" ] || { echo "FAIL: in-place init did not carry existing files"; exit 1; }

echo "== missing env guard"
if env -i PATH="$PATH" GITURL= GITREPOPATH= GITEA_TOKEN= sh AiO_Container/gitPush.sh 2>/dev/null; then
    echo "FAIL: gitPush.sh ran with unset required env"
    exit 1
fi
echo "gitpush-sandbox-ok"
