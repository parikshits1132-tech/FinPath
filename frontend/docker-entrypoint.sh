#!/bin/sh
set -e

cd /app

# Keep the bind-mounted node_modules volume in sync with package-lock.json.
# The named volume survives image rebuilds, so new dependencies must be
# installed when the lockfile hash changes (or on first run of a fresh image).
LOCK_HASH="$(sha256sum package-lock.json | awk '{print $1}')"
STAMP_FILE="node_modules/.finpath-lock-hash"

if [ ! -d node_modules ] || [ ! -f "$STAMP_FILE" ] || [ "$(cat "$STAMP_FILE" 2>/dev/null)" != "$LOCK_HASH" ]; then
  echo "Syncing frontend dependencies from package-lock.json..."
  npm ci --no-audit --no-fund
  printf '%s\n' "$LOCK_HASH" > "$STAMP_FILE"
fi

exec "$@"
