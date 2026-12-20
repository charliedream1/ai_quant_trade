#!/usr/bin/env bash
# Prepare one workspace checkout so agents can run the project.
#
# Orca calls this through `scripts.setup` in orca.yaml. It runs inside the
# workspace checkout on the environment host, with the checkout root as the
# working directory.

set -euo pipefail

root="$(pwd -P)"
cd "${root}"

if [ ! -f "pyproject.toml" ] || [ ! -f "requirements.txt" ]; then
  echo "Not an ai_quant_trade checkout: ${root}" >&2
  exit 1
fi

runtime_root="${ORCA_LAB_RUNTIME_ROOT:-${HOME}/.cache/ai_quant_trade}"
slug="$(basename "${root}")-$(printf '%s' "${root}" | sha256sum | cut -c1-12)"
workspace_runtime="${runtime_root}/workspaces/${slug}"

mkdir -p "${workspace_runtime}"
# The download cache is shared so a new workspace does not refetch every wheel.
if [ ! -e "${workspace_runtime}/cache" ]; then
  mkdir -p "${runtime_root}/cache"
  ln -s "${runtime_root}/cache" "${workspace_runtime}/cache"
fi

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required to install the project environment" >&2
  exit 1
fi

environment="${root}/.venv-secure"
setup_args=(
  --manager uv
  --profile base
  --environment "${environment}"
  --runtime-root "${workspace_runtime}"
)

# The zvec-grep helper needs Node.js; skip it instead of failing the setup
# when the host has no Node.js toolchain.
for candidate in "${HOME}/.local/share/mise/shims" "${HOME}/.local/bin" "/usr/local/bin"; do
  [ -d "${candidate}" ] || continue
  case ":${PATH}:" in
    *":${candidate}:"*) ;;
    *) export PATH="${candidate}:${PATH}" ;;
  esac
done
if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
  setup_args+=(--install-zvec)
else
  echo "Node.js is unavailable; skipping the zvec-grep helper" >&2
fi

echo "Installing the project environment in ${environment}" >&2
python3 scripts/setup_project.py "${setup_args[@]}"

echo "Project environment ready: ${environment}" >&2
