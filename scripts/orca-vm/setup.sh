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

# The project supports Python 3.12 to 3.14, but the default python3 on a host
# can be newer, so pick a supported interpreter explicitly.
python_bin=""
for candidate in python3.12 python3.13 python3.14 python3 python; do
  command -v "${candidate}" >/dev/null 2>&1 || continue
  version="$("${candidate}" -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")' 2>/dev/null || true)"
  case "${version}" in
    3.12 | 3.13 | 3.14)
      python_bin="${candidate}"
      break
      ;;
  esac
done
if [ -z "${python_bin}" ]; then
  # uv can provide a supported interpreter when the host has none.
  uv python install 3.12 >/dev/null 2>&1 || true
  python_bin="$(uv python find 3.12 2>/dev/null || true)"
fi
if [ -z "${python_bin}" ]; then
  echo "No Python interpreter between 3.12 and 3.14 was found" >&2
  exit 1
fi
echo "Using ${python_bin} ($("${python_bin}" -V 2>&1))" >&2

environment="${root}/.venv-secure"
setup_args=(
  --manager uv
  --profile base
  --python "${python_bin}"
  --environment "${environment}"
  --runtime-root "${workspace_runtime}"
)

# The core environment must install cleanly.
echo "Installing the project environment in ${environment}" >&2
python3 scripts/setup_project.py "${setup_args[@]}"

# The zvec-grep helper needs Node.js and an npm registry. It is optional, so
# a host without either keeps a working workspace instead of a failed setup.
for candidate in "${HOME}/.local/share/mise/shims" "${HOME}/.local/bin" "/usr/local/bin"; do
  [ -d "${candidate}" ] || continue
  case ":${PATH}:" in
    *":${candidate}:"*) ;;
    *) export PATH="${candidate}:${PATH}" ;;
  esac
done
if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
  echo "Installing the zvec-grep helper" >&2
  # The create script records the proxy on the checkout, so the environment
  # uses the same route to the npm registry.
  http_proxy="${ORCA_LAB_HTTP_PROXY:-$(git config --get http.proxy || true)}"
  if [ -n "${http_proxy}" ]; then
    export npm_config_proxy="${http_proxy}"
    export npm_config_https_proxy="${http_proxy}"
  fi
  if ! timeout "${ORCA_LAB_ZVEC_TIMEOUT:-600}" \
    env npm_config_fetch_retries=1 npm_config_fetch_timeout=60000 \
    python3 scripts/setup_project.py "${setup_args[@]}" --install-zvec; then
    echo "The zvec-grep helper could not be installed; the workspace stays usable without it" >&2
  fi
else
  echo "Node.js is unavailable; skipping the zvec-grep helper" >&2
fi

echo "Project environment ready: ${environment}" >&2
