#!/usr/bin/env bash
# Idempotent move of the user downtime units from openpi-* to berrymind-*.
# Copies the page into ~/berrymind-downtime, enables the new timers, then
# disables and removes the old units. Does not delete chat data or pi-pair.service.
# Prints a rollback command. Do not run this from CI.
set -euo pipefail

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OLD_DIR="${HOME}/openpi-downtime"
NEW_DIR="${HOME}/berrymind-downtime"
UNIT_DIR="${HOME}/.config/systemd/user"
ROLLBACK_DIR="${OLD_DIR}/rollback-units"

OLD_UNITS=(
  openpi-downtime-start.timer
  openpi-downtime-end.timer
  openpi-downtime-apply.service
  openpi-banner.service
)
NEW_UNITS=(
  berrymind-banner.service
  berrymind-downtime-apply.service
  berrymind-downtime-start.timer
  berrymind-downtime-end.timer
)

mkdir -p "$NEW_DIR" "$UNIT_DIR" "$ROLLBACK_DIR"
cp -f "$SCRIPT_DIR/banner.html" "$SCRIPT_DIR/banner_server.py" "$SCRIPT_DIR/berrymind-downtime.sh" "$NEW_DIR/"
chmod +x "$NEW_DIR/berrymind-downtime.sh"

for unit in "${NEW_UNITS[@]}"; do
  cp -f "$SCRIPT_DIR/$unit" "$UNIT_DIR/$unit"
done

for unit in "${OLD_UNITS[@]}"; do
  if [[ -f "$UNIT_DIR/$unit" ]]; then
    cp -f "$UNIT_DIR/$unit" "$ROLLBACK_DIR/$unit"
  fi
done

systemctl --user daemon-reload
systemctl --user enable berrymind-downtime-apply.service
systemctl --user enable --now berrymind-downtime-start.timer
systemctl --user enable --now berrymind-downtime-end.timer

for unit in "${OLD_UNITS[@]}"; do
  systemctl --user disable --now "$unit" 2>/dev/null || true
  rm -f "${UNIT_DIR}/${unit}"
done
systemctl --user daemon-reload

echo "BerryMind downtime timers are enabled. Chat files were not moved."
echo "Rollback:"
echo "  cp ${ROLLBACK_DIR}/* ${UNIT_DIR}/ && systemctl --user daemon-reload && systemctl --user disable --now berrymind-downtime-apply.service berrymind-downtime-start.timer berrymind-downtime-end.timer && systemctl --user enable --now openpi-downtime-start.timer openpi-downtime-end.timer"
