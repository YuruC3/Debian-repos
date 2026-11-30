#!/bin/sh
set -e

# Bug sweep 2026-11-30 (issues #13, #18):
#  - GROUP was "${USER:-muyu}" (typo), so a custom USER produced a bogus group.
#  - every feature gate compared against lowercase "true" while the
#    Dockerfile/compose ship "True" -> the whole if-blocks never ran.
#  - 'git clone' died under set -e on any restart where the clone already
#    existed; now guarded.

# Default to 1600 if not provided
PUID="${PUID:-1600}"
PGID="${PGID:-1600}"
USER="${USER:-muyu}"
GROUP="${GROUP:-muyu}"
CHOWNPATH="/etc/debmirror"

EXTRA_REPOS="${EXTRA_REPOS:-True}"
PROXMOX_REPOS="${PROXMOX_REPOS:-True}"
DOCKER_REPOS="${DOCKER_REPOS:-True}"
DEBIAN_REPOS="${DEBIAN_REPOS:-True}"
OPNSENSE_REPOS="${OPNSENSE_REPOS:-True}"

THE_REPO="${THE_REPO:-https://tea.shupogaki.org/YuruC3/Repo-IP-lists}"
REPO_DIR="/etc/debmirror/Repo-IP-lists"

is_true() {
    case "$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]')" in
        1|true|yes|on) return 0 ;;
        *) return 1 ;;
    esac
}

# Create group if missing
if ! getent group "$GROUP" >/dev/null 2>&1; then
    addgroup -g "$PGID" "$GROUP"
fi

# Create user if missing
if ! id -u "$USER" >/dev/null 2>&1; then
    adduser -D -u "$PUID" -G "$GROUP" "$USER"
fi

# Prepare cron file
touch /etc/crontabs/cron-jobs

# Create symlinks based on what is passed
# Also add cronjobs when applicable
if [ ! -d "$REPO_DIR/.git" ]; then
    git clone "$THE_REPO" "$REPO_DIR"
fi

if is_true "$EXTRA_REPOS"; then
    touch "$REPO_DIR"/CustomMirrorListV4
    touch "$REPO_DIR"/CustomMirrorListV6
    ln -sf "$REPO_DIR/CustomMirrorListV4" /etc/debmirror/CustomMirrorListV4
    ln -sf "$REPO_DIR/CustomMirrorListV6" /etc/debmirror/CustomMirrorListV6
fi
if is_true "$PROXMOX_REPOS"; then
    touch "$REPO_DIR"/ProxmoxMirrorListV4
    touch "$REPO_DIR"/ProxmoxMirrorListV6
    ln -sf "$REPO_DIR/ProxmoxMirrorListV4" /etc/debmirror/ProxmoxMirrorListV4
    ln -sf "$REPO_DIR/ProxmoxMirrorListV6" /etc/debmirror/ProxmoxMirrorListV6
fi
if is_true "$DOCKER_REPOS"; then
    touch "$REPO_DIR"/DockerMirrorListV4
    touch "$REPO_DIR"/DockerMirrorListV6
    ln -sf "$REPO_DIR/DockerMirrorListV4" /etc/debmirror/DockerMirrorListV4
    ln -sf "$REPO_DIR/DockerMirrorListV6" /etc/debmirror/DockerMirrorListV6
fi
if is_true "$DEBIAN_REPOS"; then
    touch "$REPO_DIR"/DebianMirrorListV4
    touch "$REPO_DIR"/DebianMirrorListV6
    ln -sf "$REPO_DIR/DebianMirrorListV4" /etc/debmirror/DebianMirrorListV4
    ln -sf "$REPO_DIR/DebianMirrorListV6" /etc/debmirror/DebianMirrorListV6
fi
if is_true "$OPNSENSE_REPOS"; then
    touch "$REPO_DIR"/OPNsenseMirrorListV4
    touch "$REPO_DIR"/OPNsenseMirrorListV6
    ln -sf "$REPO_DIR/OPNsenseMirrorListV4" /etc/debmirror/OPNsenseMirrorListV4
    ln -sf "$REPO_DIR/OPNsenseMirrorListV6" /etc/debmirror/OPNsenseMirrorListV6
fi

# one main.py run covers every enabled job (it gates on the same env vars)
echo "00 */4 * * * /etc/debmirror/venv/bin/python3 /etc/debmirror/main.py"  >> /etc/crontabs/cron-jobs
echo "30 */4 * * * /bin/sh /etc/debmirror/gitPush.sh"  >> /etc/crontabs/cron-jobs

# Configure the crontab to work
chmod 0644 /etc/crontabs/cron-jobs
crontab /etc/crontabs/cron-jobs

# Fix permissions
chown -R "$PUID:$PGID" "$CHOWNPATH"

# Drop privileges & run command (crond and its jobs then run as $PUID)
exec su-exec "$PUID:$PGID" "$@"
