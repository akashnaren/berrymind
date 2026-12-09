#!/usr/bin/env bash
# Target list parsing and per-target SSH setup for deploy_pis.sh. Source only.

targets_load() {
  local file="$1" line name tree
  TARGET_NAMES=()
  TARGET_TREES=()
  while IFS= read -r line || [[ -n "${line}" ]]; do
    line="${line%%#*}"
    read -r name tree _ <<<"${line}"
    [[ -z "${name}" ]] && continue
    if [[ ! "${name}" =~ ^[a-z][a-z0-9]*$ || -z "${tree}" ]]; then
      echo "deploy_pis: bad target row: ${line}" >&2
      return 1
    fi
    TARGET_NAMES+=("${name}")
    TARGET_TREES+=("${tree}")
  done <"${file}"
  if [[ ${#TARGET_NAMES[@]} -eq 0 ]]; then
    echo "deploy_pis: no targets in ${file}" >&2
    return 1
  fi
}

target_prefix() {
  printf '%s' "$1" | tr '[:lower:]' '[:upper:]'
}

target_get() {
  local var
  var="$(target_prefix "$1")_$2"
  printf '%s' "${!var:-}"
}

target_tree() {
  local name="$1" default="$2" override base
  override="$(target_get "${name}" PAIR_DIR)"
  TREE="${override:-${default}}"
  case "${TREE}" in
    *'*'*|*'?'*|*'['*|*..*|/*)
      echo "deploy_pis: ${name}: tree must be a relative path without globs or .. (got ${TREE}). Refusing --delete." >&2
      return 1
      ;;
  esac
  base="${TREE%/}"
  base="${base##*/}"
  if [[ "${base}" != "pi-pair" ]]; then
    echo "deploy_pis: ${name}: tree must end in pi-pair (got ${TREE}). Refusing --delete elsewhere." >&2
    return 1
  fi
  TREE="${TREE%/}"
}

targets_require_secrets() {
  local name p key port
  local missing=()
  for name in "$@"; do
    p="$(target_prefix "${name}")"
    [[ -n "$(target_get "${name}" SSH_HOST)" ]] || missing+=("${p}_SSH_HOST")
    [[ -n "$(target_get "${name}" SSH_USER)" ]] || missing+=("${p}_SSH_USER")
    key="$(target_get "${name}" SSH_KEY)"
    [[ -n "${key}" ]] || missing+=("${p}_SSH_KEY")
    if [[ -n "${key}" ]]; then
      case "${key}" in
        /*|~/*) echo "deploy_pis: ${p}_SSH_KEY must be key text, not a path" >&2; return 1 ;;
      esac
      case "${key}" in
        *"PRIVATE KEY"*) ;;
        *) echo "deploy_pis: ${p}_SSH_KEY does not look like a private key" >&2; return 1 ;;
      esac
    fi
    port="$(target_get "${name}" SSH_PORT)"
    if [[ -n "${port}" ]] && { [[ ! "${port}" =~ ^[0-9]+$ ]] || [[ "${port}" -lt 1 || "${port}" -gt 65535 ]]; }; then
      echo "deploy_pis: ${p}_SSH_PORT must be a TCP port" >&2
      return 1
    fi
  done
  if [[ ${#missing[@]} -gt 0 ]]; then
    echo "deploy_pis: missing required secrets: ${missing[*]}" >&2
    return 1
  fi
}

# Sets SSH (array), SSH_DEST, REMOTE_SHELL for one target. Host keys come from a
# keyscan with StrictHostKeyChecking=yes, as pi3_ssh.sh does.
target_connect() {
  local name="$1" dir host user port
  host="$(target_get "${name}" SSH_HOST)"
  user="$(target_get "${name}" SSH_USER)"
  port="$(target_get "${name}" SSH_PORT)"
  port="${port:-22}"
  dir="${WORK_DIR}/${name}"
  if [[ ! -d "${dir}" ]]; then
    mkdir -p "${dir}"
    printf '%s\n' "$(target_get "${name}" SSH_KEY)" >"${dir}/id"
    chmod 600 "${dir}/id"
    if ! ssh-keyscan -p "${port}" -T 10 -H "${host}" >"${dir}/known_hosts" 2>/dev/null \
      || [[ ! -s "${dir}/known_hosts" ]]; then
      rm -rf "${dir}"
      echo "deploy_pis: ${name}: ssh-keyscan failed. Refusing to disable host-key checks." >&2
      return 1
    fi
  fi
  SSH=(ssh -i "${dir}/id" -p "${port}" -o BatchMode=yes -o IdentitiesOnly=yes
    -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=${dir}/known_hosts" -o ConnectTimeout=15)
  # shellcheck disable=SC2034 # read by deploy_pis.sh
  SSH_DEST="${user}@${host}"
  # shellcheck disable=SC2034 # read by deploy_pis.sh
  REMOTE_SHELL="$(printf '%q ' "${SSH[@]}")"
}
