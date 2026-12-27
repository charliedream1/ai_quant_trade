#!/usr/bin/env bash
# Remove the per-workspace environment that create.sh prepared.
#
# Orca pipes the lifecycle payload on stdin. The payload names the resource
# this recipe created; nothing outside the configured remote base directory is
# ever touched.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/orca-vm/lib.sh
source "${SCRIPT_DIR}/lib.sh"

payload="$(cat)"

read -r resource_id recipe_id instance_id <<EOF
$(printf '%s' "${payload}" | python3 -c '
import json
import sys

try:
    data = json.load(sys.stdin)
except ValueError:
    data = {}
result = data.get("recipeResult") or {}
user_data = result.get("userData") or {}
print(user_data.get("resourceId") or "")
print(data.get("recipeId") or "")
print(data.get("instanceId") or "")
')
EOF

remote_base="$(orca_lab_value ORCA_LAB_REMOTE_BASE remoteBaseDir "")"
if [ -z "${remote_base}" ]; then
  echo "remoteBaseDir must be set through the environment or the state file" >&2
  exit 1
fi

if [ -z "${resource_id}" ]; then
  if [ -z "${recipe_id}" ] || [ -z "${instance_id}" ]; then
    echo "No resource id in the lifecycle payload and no instance id to rebuild it from" >&2
    exit 1
  fi
  resource_id="${remote_base%/}/$(orca_lab_sanitize "${recipe_id}")-$(orca_lab_sanitize "${instance_id}")"
fi

case "${resource_id}" in
  "${remote_base%/}"/*) ;;
  *)
    echo "Refusing to remove ${resource_id}: it is outside ${remote_base}" >&2
    exit 1
    ;;
esac

orca_lab_build_ssh

echo "Removing ${resource_id} on ${ORCA_LAB_SSH_TARGET}" >&2

remote_script="$(cat <<'REMOTE'
set -euo pipefail

base="$1"
target="$2"

case "${target}" in
  "${base}"/*) ;;
  *)
    echo "refusing to remove ${target} outside ${base}" >&2
    exit 1
    ;;
esac

repo_dir="${target}/repo"
if [ -d "${repo_dir}/.git" ]; then
  cd "${repo_dir}"
  # The primary checkout is created per workspace, so every worktree it
  # registered belongs to this workspace and can go with it.
  while read -r worktree; do
    [ -n "${worktree}" ] || continue
    [ "${worktree}" = "${repo_dir}" ] && continue
    git worktree remove --force "${worktree}" 2>/dev/null || rm -rf "${worktree}"
  done < <(git worktree list --porcelain | sed -n 's/^worktree //p')
  git worktree prune || true
fi

rm -rf "${target}"
REMOTE
)"

orca_lab_ssh_run_args "${remote_script}" "${remote_base%/}" "${resource_id}"

echo "Removed ${resource_id}" >&2
