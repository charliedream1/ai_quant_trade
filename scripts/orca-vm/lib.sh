#!/usr/bin/env bash
# Shared helpers for the per-workspace environment recipe scripts.
#
# Every setting resolves in the same order: environment variable, then the
# machine-local state file, then the built-in fallback. The state file holds
# non-secret wiring only and is not committed to Git.

set -euo pipefail

ORCA_LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ORCA_LAB_STATE_FILE="${ORCA_LAB_STATE_FILE:-${ORCA_LAB_DIR}/state.json}"
ORCA_LAB_SCP_EXTRA_OPTS=()

# orca_lab_state_value <key>: read one value from the state file.
orca_lab_state_value() {
  local key="$1"
  [ -f "${ORCA_LAB_STATE_FILE}" ] || return 0
  python3 - "${ORCA_LAB_STATE_FILE}" "${key}" <<'PY'
import json
import sys

path, key = sys.argv[1], sys.argv[2]
try:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
except (OSError, ValueError):
    sys.exit(0)

value = data.get(key) if isinstance(data, dict) else None
if value is None:
    sys.exit(0)
if isinstance(value, bool):
    sys.stdout.write("true" if value else "false")
else:
    sys.stdout.write(str(value))
PY
}

# orca_lab_value <ENV_NAME> <STATE_KEY> [FALLBACK]
orca_lab_value() {
  local env_name="$1" state_key="$2" fallback="${3:-}" value=""
  value="$(printenv "${env_name}" 2>/dev/null || true)"
  if [ -z "${value}" ]; then
    value="$(orca_lab_state_value "${state_key}")"
  fi
  if [ -z "${value}" ]; then
    value="${fallback}"
  fi
  printf '%s' "${value}"
}

# orca_lab_http_proxy: the proxy the environment host uses for HTTPS traffic.
orca_lab_http_proxy() {
  orca_lab_value ORCA_LAB_HTTP_PROXY httpProxy ""
}

# orca_lab_quote <value>: quote one value for a POSIX shell.
orca_lab_quote() {
  local value="$1"
  printf "'%s'" "${value//\'/\'\\\'\'}"
}

# orca_lab_sanitize <value>: keep only characters that are safe in a path.
orca_lab_sanitize() {
  local value="$1"
  printf '%s' "${value}" | sed -e 's/[^A-Za-z0-9._-]/-/g' -e 's/-\{2,\}/-/g' | cut -c1-48
}

# orca_lab_build_ssh: resolve the SSH target and its options.
orca_lab_build_ssh() {
  local host user port identity jump
  host="$(orca_lab_value ORCA_LAB_SSH_HOST sshHost "")"
  user="$(orca_lab_value ORCA_LAB_SSH_USER sshUser "")"
  port="$(orca_lab_value ORCA_LAB_SSH_PORT sshPort "22")"
  identity="$(orca_lab_value ORCA_LAB_IDENTITY_FILE identityFile "")"
  jump="$(orca_lab_value ORCA_LAB_JUMP_HOST jumpHost "")"

  if [ -z "${host}" ] || [ -z "${user}" ]; then
    echo "sshHost and sshUser must be set through the environment or the state file" >&2
    return 1
  fi

  ORCA_LAB_SSH_TARGET="${user}@${host}"
  ORCA_LAB_SSH_PORT_RESOLVED="${port}"
  ORCA_LAB_SCP_EXTRA_OPTS=()
  ORCA_LAB_SSH_OPTS=(
    -p "${port}"
    -o BatchMode=yes
    -o StrictHostKeyChecking=yes
    -o ConnectTimeout=20
  )
  if [ -n "${identity}" ]; then
    ORCA_LAB_SSH_OPTS+=(-i "${identity}" -o IdentitiesOnly=yes)
    ORCA_LAB_SCP_EXTRA_OPTS+=(-i "${identity}" -o IdentitiesOnly=yes)
  fi
  if [ -n "${jump}" ]; then
    ORCA_LAB_SSH_OPTS+=(-J "${jump}")
    ORCA_LAB_SCP_EXTRA_OPTS+=(-J "${jump}")
  fi
}

# orca_lab_ssh_run <script>: run a bash script on the SSH host.
orca_lab_ssh_run() {
  local script="$1"
  ssh "${ORCA_LAB_SSH_OPTS[@]}" "${ORCA_LAB_SSH_TARGET}" "bash -s" <<<"${script}"
}

# orca_lab_ssh_run_args <script> [arg ...]: run a bash script with arguments.
orca_lab_ssh_run_args() {
  local script="$1"
  shift
  local quoted=()
  local argument
  for argument in "$@"; do
    quoted+=("$(orca_lab_quote "${argument}")")
  done
  ssh "${ORCA_LAB_SSH_OPTS[@]}" "${ORCA_LAB_SSH_TARGET}" \
    "bash -s -- ${quoted[*]}" <<<"${script}"
}

# orca_lab_scp <local-path> <remote-path>: copy one file to the SSH host.
orca_lab_scp() {
  local local_path="$1" remote_path="$2"
  scp -P "${ORCA_LAB_SSH_PORT_RESOLVED}" \
    -o BatchMode=yes \
    -o StrictHostKeyChecking=yes \
    -o ConnectTimeout=20 \
    "${ORCA_LAB_SCP_EXTRA_OPTS[@]}" \
    "${local_path}" "${ORCA_LAB_SSH_TARGET}:${remote_path}"
}
