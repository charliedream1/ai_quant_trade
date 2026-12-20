#!/usr/bin/env bash
# Create one per-workspace environment on the SSH host.
#
# The script reserves stdout for the single recipe-result JSON object and
# sends every progress line to stderr, so a stray echo cannot corrupt the
# result Orca parses.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/orca-vm/lib.sh
source "${SCRIPT_DIR}/lib.sh"

recipe_id="$(orca_lab_sanitize "${ORCA_RECIPE_ID:-orca-lab}")"
instance_id="$(orca_lab_sanitize "${ORCA_VM_INSTANCE_ID:-}")"
if [ -z "${instance_id}" ]; then
  instance_id="$(date -u +%Y%m%d%H%M%S)-$$"
fi

remote_base="$(orca_lab_value ORCA_LAB_REMOTE_BASE remoteBaseDir "")"
repo_url="$(orca_lab_value ORCA_LAB_REPO_URL repoUrl "")"
push_url="$(orca_lab_value ORCA_LAB_PUSH_URL pushUrl "")"
repo_ref="$(orca_lab_value ORCA_LAB_REPO_REF repoRef "master")"
label="$(orca_lab_value ORCA_LAB_LABEL label "orca-lab")"
http_proxy="$(orca_lab_http_proxy)"

if [ -z "${remote_base}" ] || [ -z "${repo_url}" ]; then
  echo "remoteBaseDir and repoUrl must be set through the environment or the state file" >&2
  exit 1
fi

orca_lab_build_ssh

host="$(orca_lab_value ORCA_LAB_SSH_HOST sshHost "")"
ssh_port="$(orca_lab_value ORCA_LAB_SSH_PORT sshPort "22")"
ssh_user="$(orca_lab_value ORCA_LAB_SSH_USER sshUser "")"
identity_file="$(orca_lab_value ORCA_LAB_IDENTITY_FILE identityFile "")"

instance_dir="${remote_base%/}/${recipe_id}-${instance_id}"
repo_dir="${instance_dir}/repo"

echo "Preparing ${repo_dir} on ${ORCA_LAB_SSH_TARGET}" >&2

# The environment host usually reaches GitHub far more slowly than the
# desktop reaches it over the LAN, so the history travels as a git bundle and
# the remote keeps GitHub as its origin for later fetches.
bundle_dir="$(mktemp -d)"
bundle_file="${bundle_dir}/repo.bundle"
remote_prepared=0
cleanup() {
  local status=$?
  rm -rf "${bundle_dir}"
  if [ "${status}" -ne 0 ] && [ "${remote_prepared}" -eq 0 ]; then
    echo "Preparation failed; removing ${instance_dir}" >&2
    orca_lab_ssh_run_args 'set -euo pipefail; rm -rf "$1"' "${instance_dir}" >&2 || true
  fi
  exit "${status}"
}
trap cleanup EXIT

echo "Bundling the local checkout history" >&2
git bundle create "${bundle_file}" --all

orca_lab_ssh_run_args 'set -euo pipefail; mkdir -p "$1"' "${instance_dir}"
echo "Copying the repository bundle" >&2
orca_lab_scp "${bundle_file}" "${instance_dir}/repo.bundle"

remote_script="$(cat <<'REMOTE'
set -euo pipefail

repo_url="$1"
repo_ref="$2"
push_url="$3"
instance_dir="$4"
repo_dir="$5"
bundle="$6"
http_proxy="$7"

export GIT_TERMINAL_PROMPT=0

mkdir -p "${instance_dir}"
if [ ! -d "${repo_dir}/.git" ]; then
  rm -rf "${repo_dir}"
  git clone --quiet "${bundle}" "${repo_dir}"
fi

cd "${repo_dir}"
# The bundle supplied the history; GitHub stays the origin so the workspace
# can fetch later.
git remote set-url origin "${repo_url}"
if [ -n "${push_url}" ]; then
  git remote set-url --push origin "${push_url}"
fi
# A direct route to GitHub is often slow or blocked on the environment host;
# the proxy keeps fetch and push within the doctor's time budget.
if [ -n "${http_proxy}" ]; then
  git config http.proxy "${http_proxy}"
fi
rm -f "${bundle}"

printf '%s\n' "$(git rev-parse HEAD)"
REMOTE
)"

if ! orca_lab_ssh_run_args "${remote_script}" \
  "${repo_url}" "${repo_ref}" "${push_url}" "${instance_dir}" "${repo_dir}" \
  "${instance_dir}/repo.bundle" "${http_proxy}" >&2; then
  exit 1
fi
remote_prepared=1

python3 - "${label}" "${host}" "${ssh_port}" "${ssh_user}" "${identity_file}" \
  "${repo_dir}" "${instance_dir}" <<'PY'
import json
import sys

label, host, port, username, identity, project_root, resource_id = sys.argv[1:8]

target = {"label": label, "host": host, "port": int(port), "username": username}
if identity:
    target["identityFile"] = identity
    target["identitiesOnly"] = True

result = {
    "schemaVersion": 1,
    "connection": {
        "type": "ssh",
        "projectRoot": project_root,
        "target": target,
    },
    "userData": {"provider": "ssh", "resourceId": resource_id},
}

sys.stdout.write(json.dumps(result) + "\n")
PY
