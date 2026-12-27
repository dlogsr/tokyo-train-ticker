#!/usr/bin/env bash
# Deploy this working tree to the Pi: full sync into /opt, record the commit,
# reinstall deps if requirements changed, restart services.
#
#   pi/deploy.sh            deploy
#   pi/deploy.sh --dry-run  show what would change, touch nothing
#
# Override the target with PI_HOST=user@host.
set -euo pipefail

PI_HOST="${PI_HOST:-dlogsr@dlogsr-pi.local}"
INSTALL_DIR="/opt/tokyo-train-ticker"
SERVICES="tokyo-train-backend tokyo-train-display"

cd "$(dirname "$0")/.."

DRY_RUN=""
[ "${1:-}" = "--dry-run" ] && DRY_RUN="--dry-run"

VERSION="$(git describe --always --dirty)"
if [ -n "$(git status --porcelain)" ]; then
  echo "WARNING: working tree has uncommitted changes — deploying them as $VERSION"
fi

# -c compares contents, so timestamp-only differences don't count as changes.
# Excluded paths are never sent and (without --delete-excluded) never deleted
# on the Pi, so .env, venv and the Pi-only VERSION file survive.
CHANGES=$(rsync -rlptzic --delete $DRY_RUN --rsync-path="sudo rsync" \
  --exclude=.git --exclude=.claude --exclude=.github --exclude=android \
  --exclude=data --exclude=venv --exclude=.env --exclude=VERSION \
  --exclude=__pycache__ --exclude='*.pyc' --exclude=.DS_Store --exclude='*.log' \
  ./ "$PI_HOST:$INSTALL_DIR/")
# Keep only real transfers and deletions, not timestamp-only touch-ups
CHANGES=$(echo "$CHANGES" | grep -E '^(<f|\*deleting|cL)' || true)

echo "${CHANGES:-(no file changes)}"
if [ -n "$DRY_RUN" ]; then
  echo "Dry run — nothing changed on the Pi."
  exit 0
fi

REINSTALL=""
echo "$CHANGES" | grep -q '^<f.* backend/requirements.txt$' && REINSTALL=1

ssh "$PI_HOST" "set -e
  cd $INSTALL_DIR
  echo '$VERSION' | sudo tee VERSION >/dev/null
  sudo chown -R \$(id -u):\$(id -g) backend frontend pi VERSION
  if [ -n '$REINSTALL' ]; then
    echo 'requirements.txt changed — reinstalling deps'
    sudo venv/bin/pip install -q -r backend/requirements.txt
  fi
  sudo systemctl restart $SERVICES
  for i in \$(seq 1 60); do curl -sf localhost:8000/api/status >/dev/null && break; sleep 1; done
  curl -sf localhost:8000/api/status >/dev/null || { echo 'Backend did not come up'; exit 1; }
  systemctl is-active $SERVICES"

echo "Deployed $VERSION to $PI_HOST"
