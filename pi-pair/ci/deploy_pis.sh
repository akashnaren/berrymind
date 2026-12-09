#!/usr/bin/env bash
# Lockstep deploy of pi-pair to every Pi in ci/pi-targets.conf, in file order.
# The first row is the canary. Each Pi is snapshotted, synced, stamped, restarted,
# and must report /health ok with the deployed commit before the next Pi starts.
# A Pi that fails is rolled back to its snapshot and the run stops; Pis after it are
# not touched. A final pass checks every /health commit against the deployed sha.
#
# Environment:
#   DEPLOY_SHA            Full 40-hex sha to deploy. Default: git rev-parse HEAD.
#   PI_TARGETS_FILE       Target list. Default: ci/pi-targets.conf.
#   <NAME>_SSH_HOST/USER/KEY  Required per target (NAME upper-case, e.g. PI2_SSH_HOST).
#   <NAME>_SSH_PORT       Optional. <NAME>_PAIR_DIR optionally overrides the tree.
#   DEPLOY_POLL_INTERVAL, DEPLOY_IDLE_TIMEOUT, DEPLOY_HEALTH_TIMEOUT  Seconds (2, 60, 120).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PAIR_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DATA_DIR="${PAIR_DIR}/data"
EXCLUDES="${SCRIPT_DIR}/rsync-excludes.txt"
TARGETS_FILE="${PI_TARGETS_FILE:-${SCRIPT_DIR}/pi-targets.conf}"
POLL="${DEPLOY_POLL_INTERVAL:-2}"
IDLE_TIMEOUT="${DEPLOY_IDLE_TIMEOUT:-60}"
HEALTH_TIMEOUT="${DEPLOY_HEALTH_TIMEOUT:-120}"
HEALTH_PORT=18080
SNAPSHOT_ROOT=".pi-pair-rollback"
# shellcheck source=pi-pair/ci/stamp_file.sh
source "${SCRIPT_DIR}/stamp_file.sh"
# shellcheck source=pi-pair/ci/pi_targets.sh
source "${SCRIPT_DIR}/pi_targets.sh"

DRY_RUN=0
PLAN=0

usage() {
  cat <<'EOF2'
Usage: deploy_pis.sh [--dry-run | --plan]

  --dry-run   rsync -n against every target. No snapshot, restart, or health check.
  --plan      Print targets, order, and trees. No SSH, secrets not required.
EOF2
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --plan) PLAN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "deploy_pis: unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done
if [[ "${PLAN}" -eq 1 && "${DRY_RUN}" -eq 1 ]]; then
  echo "deploy_pis: pass only one of --plan or --dry-run" >&2
  exit 2
fi

DEPLOY_SHA="${DEPLOY_SHA:-$(git -C "${PAIR_DIR}" rev-parse HEAD 2>/dev/null || true)}"
if [[ ! "${DEPLOY_SHA}" =~ ^[0-9a-f]{40}$ ]]; then
  echo "deploy_pis: DEPLOY_SHA must be a full 40-character lowercase hex sha" >&2
  exit 1
fi
EXPECT="${DEPLOY_SHA:0:12}"

[[ -f "${EXCLUDES}" ]] || { echo "deploy_pis: missing ${EXCLUDES}" >&2; exit 1; }
targets_load "${TARGETS_FILE}"

TREES=()
for i in "${!TARGET_NAMES[@]}"; do
  target_tree "${TARGET_NAMES[$i]}" "${TARGET_TREES[$i]}"
  TREES+=("${TREE}")
done

print_plan() {
  local i
  echo "deploy_pis plan: sha ${DEPLOY_SHA} (health commit ${EXPECT})"
  for i in "${!TARGET_NAMES[@]}"; do
    local role="then"
    [[ "${i}" -eq 0 ]] && role="canary"
    echo "  $((i + 1)). ${TARGET_NAMES[$i]} (${role}) tree ~/${TREES[$i]}/ snapshot ~/${SNAPSHOT_ROOT}/${TARGET_NAMES[$i]}/"
  done
  echo "  on failure: roll back that Pi from its snapshot, stop, leave later Pis untouched"
  echo "  final: every /health commit must equal ${EXPECT}"
}

if [[ "${PLAN}" -eq 1 ]]; then
  print_plan
  exit 0
fi

python3 "${SCRIPT_DIR}/validate_data_stack.py" \
  --data "${DATA_DIR}" --report "${SCRIPT_DIR}/out/data-stack-report.json"
targets_require_secrets "${TARGET_NAMES[@]}"
for tool in rsync ssh ssh-keyscan; do
  command -v "${tool}" >/dev/null 2>&1 || { echo "deploy_pis: ${tool} is not installed" >&2; exit 1; }
done

umask 077
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "${WORK_DIR}"' EXIT

remote() {
  "${SSH[@]}" "${SSH_DEST}" "$@"
}

# Sets HEALTH_OK (1/0), HEALTH_COMMIT, HEALTH_IN_FLIGHT, HEALTH_WAITING.
read_health() {
  local body parsed
  HEALTH_OK="" HEALTH_COMMIT="" HEALTH_IN_FLIGHT="" HEALTH_WAITING=""
  body="$(remote "curl -sS --max-time 5 http://127.0.0.1:${HEALTH_PORT}/health")" || return 1
  parsed="$(printf '%s' "${body}" | python3 -c '
import json, sys
try:
    doc = json.loads(sys.stdin.read())
except json.JSONDecodeError:
    raise SystemExit(1)
if not isinstance(doc, dict):
    raise SystemExit(1)
def as_int(v):
    return str(v) if isinstance(v, int) and not isinstance(v, bool) else ""
commit = doc.get("commit")
print("1" if doc.get("ok") is True else "0")
print(commit if isinstance(commit, str) else "")
print(as_int(doc.get("in_flight")))
print(as_int(doc.get("waiting")))
')" || return 1
  { read -r HEALTH_OK; read -r HEALTH_COMMIT; read -r HEALTH_IN_FLIGHT; read -r HEALTH_WAITING; } <<<"${parsed}"
}

wait_idle() {
  local deadline=$((SECONDS + IDLE_TIMEOUT))
  while [[ "${SECONDS}" -le "${deadline}" ]]; do
    if read_health && [[ "${HEALTH_IN_FLIGHT}" == "0" && "${HEALTH_WAITING}" == "0" ]]; then
      return 0
    fi
    sleep "${POLL}"
  done
  echo "deploy_pis: idle wait elapsed; in-flight chats are dropped; restarting anyway" >&2
}

restart_unit() {
  # shellcheck disable=SC2016 # id -u has to expand on the Pi
  remote 'XDG_RUNTIME_DIR=/run/user/$(id -u) systemctl --user restart pi-pair.service'
}

# Waits for /health ok with the expected commit after a restart.
wait_healthy() {
  local deadline=$((SECONDS + HEALTH_TIMEOUT))
  while [[ "${SECONDS}" -le "${deadline}" ]]; do
    if read_health && [[ "${HEALTH_OK}" == "1" && "${HEALTH_COMMIT}" == "${EXPECT}" ]]; then
      return 0
    fi
    sleep "${POLL}"
  done
  return 1
}

snapshot() {
  local name="$1" tree="$2"
  remote "if [ -d $(printf %q "${tree}") ]; then mkdir -p $(printf %q "${SNAPSHOT_ROOT}/${name}") && rsync -a --delete --exclude-from=- $(printf %q "${tree}")/ $(printf %q "${SNAPSHOT_ROOT}/${name}")/ && echo snapshot-ok; else echo snapshot-none; fi" \
    <"${EXCLUDES}"
}

rollback() {
  local name="$1" tree="$2"
  echo "deploy_pis: ${name}: rolling back from ~/${SNAPSHOT_ROOT}/${name}/" >&2
  if remote "rsync -a --delete --exclude-from=- $(printf %q "${SNAPSHOT_ROOT}/${name}")/ $(printf %q "${tree}")/" <"${EXCLUDES}" \
    && restart_unit; then
    return 0
  fi
  echo "deploy_pis: ${name}: ROLLBACK FAILED; intervene by hand" >&2
  return 1
}

sync_tree() {
  local tree="$1" flags=(-a --delete --human-readable --exclude-from "${EXCLUDES}" --exclude DEPLOYED_SHA -v)
  remote "rm -f -- $(printf %q "${tree}")/DEPLOYED_SHA" || return 1
  rsync "${flags[@]}" -e "${REMOTE_SHELL}" "${PAIR_DIR}/" "${SSH_DEST}:${tree}/" || return 1
  stamp_write "${PAIR_DIR}" "${DEPLOY_SHA}"
  rsync -a --checksum -v -e "${REMOTE_SHELL}" "${PAIR_DIR}/DEPLOYED_SHA" "${SSH_DEST}:${tree}/DEPLOYED_SHA"
}

deploy_one() {
  local name="$1" tree="$2" snap
  target_connect "${name}" || return 1
  if [[ "${DRY_RUN}" -eq 1 ]]; then
    rsync -a --delete --human-readable --exclude-from "${EXCLUDES}" --exclude DEPLOYED_SHA \
      -n --itemize-changes -e "${REMOTE_SHELL}" "${PAIR_DIR}/" "${SSH_DEST}:${tree}/"
    return $?
  fi
  snap="$(snapshot "${name}" "${tree}")" || { echo "deploy_pis: ${name}: snapshot failed" >&2; return 1; }
  if [[ "${snap}" != *snapshot-ok* ]]; then
    echo "deploy_pis: ${name}: no previous tree; nothing to roll back to" >&2
  fi
  if sync_tree "${tree}" && wait_idle && restart_unit && wait_healthy; then
    echo "deploy_pis: ${name}: healthy at ${EXPECT}"
    return 0
  fi
  echo "deploy_pis: ${name}: deploy or health failed" >&2
  if [[ "${snap}" == *snapshot-ok* ]]; then
    rollback "${name}" "${tree}" || true
  fi
  return 1
}

print_plan
for i in "${!TARGET_NAMES[@]}"; do
  if ! deploy_one "${TARGET_NAMES[$i]}" "${TREES[$i]}"; then
    echo "deploy_pis: stopping at ${TARGET_NAMES[$i]}; later Pis untouched" >&2
    exit 1
  fi
done

if [[ "${DRY_RUN}" -eq 1 ]]; then
  exit 0
fi

failed=0
for name in "${TARGET_NAMES[@]}"; do
  target_connect "${name}" || { failed=1; continue; }
  if read_health && [[ "${HEALTH_OK}" == "1" && "${HEALTH_COMMIT}" == "${EXPECT}" ]]; then
    echo "deploy_pis: final ${name}: commit ${HEALTH_COMMIT} ok"
  else
    echo "deploy_pis: final ${name}: expected ${EXPECT}, got ok=${HEALTH_OK:-?} commit=${HEALTH_COMMIT:-?}" >&2
    failed=1
  fi
done
if [[ "${failed}" -ne 0 ]]; then
  echo "deploy_pis: lockstep check failed" >&2
  exit 1
fi
echo "deploy_pis: all ${#TARGET_NAMES[@]} Pis at ${EXPECT}"
