#!/bin/sh
# Updates the Thaddaeus Trader web app from the latest GitHub release (or a given tag).
#
#   sudo dagobert-update            install the latest release if it is newer
#   sudo dagobert-update --check    only show installed and latest version
#   sudo dagobert-update v1.2.0     install exactly this release (also downgrade)
#   sudo dagobert-update --force    reinstall the latest release
#
# Steps: download binary + SHA256SUMS, verify the checksum, keep the old binary
# as .bak, swap the binary, restart the service and wait until /api/health
# answers. Otherwise the old binary is restored and the service restarted again.
#
# Install: sudo install -m 755 deploy/dagobert-update.sh /usr/local/bin/dagobert-update
# Settings (optional, shell syntax): /etc/default/dagobert-update, e.g. APP_DIR=/srv/app
set -eu

check_only=0; force=0; tag=""
for arg in "$@"; do
    case "$arg" in
        --check) check_only=1 ;;
        --force) force=1 ;;
        v*) tag=$arg ;;
        *) echo "dagobert-update: unknown argument: $arg" >&2; exit 1 ;;
    esac
done

CONF=${CONF:-/etc/default/dagobert-update}
[ -f "$CONF" ] && . "$CONF"

REPO=${REPO:-keep-hueggede/tradingPipeline}
APP_DIR=${APP_DIR:-/var/www/dagobert.rwx-dev.de}
BIN=${BIN:-thaddaeus}
SERVICE=${SERVICE:-dagobert}
HEALTH_URL=${HEALTH_URL:-http://127.0.0.1:8050/api/health}   # "" = only check the service
HEALTH_TIMEOUT=${HEALTH_TIMEOUT:-180}   # the app loads market data before it listens
LOCK=${LOCK:-/run/dagobert-update.lock}

die() { echo "dagobert-update: $*" >&2; exit 1; }
log() { echo "dagobert-update: $*"; }

[ "$check_only" = 1 ] || [ "$(id -u)" = 0 ] || die "must run as root (sudo)"
[ -d "$APP_DIR" ] || die "$APP_DIR does not exist"

exec 9>"$LOCK"
flock -n 9 || die "another update is running"

installed=$(cat "$APP_DIR/.release" 2>/dev/null || echo "none")
latest=$(curl -fsSI "https://github.com/$REPO/releases/latest" \
    | sed -n 's#^[Ll]ocation: .*/releases/tag/\([^[:space:]]*\).*#\1#p' | tr -d '\r')
[ -n "$latest" ] || die "no release found for $REPO"
[ -n "$tag" ] || tag=$latest

log "$BIN installed: $installed, latest: $latest"
[ "$check_only" = 1 ] && exit 0
if [ "$tag" = "$installed" ] && [ "$force" = 0 ]; then
    log "already up to date"
    exit 0
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base="https://github.com/$REPO/releases/download/$tag"
log "downloading $BIN $tag"
curl -fsSL -o "$tmp/$BIN" "$base/$BIN" || die "download of $base/$BIN failed"
curl -fsSL -o "$tmp/SHA256SUMS" "$base/SHA256SUMS" || die "download of SHA256SUMS failed"
(cd "$tmp" && grep "[ *]$BIN\$" SHA256SUMS | sha256sum -c --status -) || die "checksum mismatch - nothing changed"

healthy() {
    i=0
    while [ "$i" -lt "$HEALTH_TIMEOUT" ]; do
        if systemctl is-active --quiet "$SERVICE" \
            && { [ -z "$HEALTH_URL" ] || curl -fs -o /dev/null --max-time 3 "$HEALTH_URL"; }; then
            return 0
        fi
        sleep 3; i=$((i + 3))
    done
    return 1
}

target="$APP_DIR/$BIN"
[ -f "$target" ] && cp -p "$target" "$target.bak"
owner=$(stat -c %U:%G "$APP_DIR")
install -m 755 -o "${owner%%:*}" -g "${owner#*:}" "$tmp/$BIN" "$target.new"
mv -f "$target.new" "$target"

log "restarting $SERVICE"
systemctl restart "$SERVICE"
if healthy; then
    echo "$tag" > "$APP_DIR/.release"
    log "updated to $tag (previous binary: $target.bak)"
    exit 0
fi

[ -f "$target.bak" ] || die "$SERVICE did not come up and there is no backup - check: journalctl -u $SERVICE"
log "$SERVICE did not come up - rolling back to the previous binary"
cp -p "$target.bak" "$target"
systemctl restart "$SERVICE"
healthy || die "rollback did not come up either - check: journalctl -u $SERVICE"
die "update to $tag failed, previous version restored - check: journalctl -u $SERVICE"
