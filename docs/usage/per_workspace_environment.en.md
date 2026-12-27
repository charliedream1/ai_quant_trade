# Per-Workspace Environment

This repository ships an Orca `environmentRecipes` entry so every Orca workspace runs in its own
disposable Linux checkout instead of sharing one directory. The recipe uses SSH mode: the create
script prepares a checkout on a persistent host, Orca dials into that host over its SSH relay, and
`scripts.setup` then prepares the project environment inside the workspace checkout.

## Pieces

| File | Purpose |
| --- | --- |
| `orca.yaml` | Declares `scripts.setup` and `environmentRecipes` (recipe id, create and destroy scripts, timeouts) |
| `scripts/orca-vm/create.sh` | Prepares the checkout on the environment host and prints the single recipe-result JSON |
| `scripts/orca-vm/destroy.sh` | Reads the lifecycle payload and removes that workspace's checkout |
| `scripts/orca-vm/setup.sh` | Environment preparation entry point inside the workspace checkout, called by `scripts.setup` |
| `scripts/orca-vm/lib.sh` | Shared value resolution and SSH helpers |
| `scripts/orca-vm/state.example.json` | Sample of the machine-specific configuration |
| `scripts/orca-vm/state.json` | The real local configuration, ignored by `.gitignore` and never distributed |

## Host Configuration

Copy the sample and fill in the local values. The file holds non-secret wiring only.

```bash
cp scripts/orca-vm/state.example.json scripts/orca-vm/state.json
```

| Key | Meaning |
| --- | --- |
| `sshHost` / `sshPort` / `sshUser` | Address, port, and login user of the environment host |
| `identityFile` | Desktop private key path; leave empty to use the default SSH lookup |
| `jumpHost` | Bastion (`user@host`); use it or `proxyCommand`, never both |
| `remoteBaseDir` | Parent directory for every workspace directory |
| `repoUrl` | Clone source |
| `pushUrl` | Push target; leave empty to keep the clone URL for pushes |
| `repoRef` | Base branch of the checkout |
| `label` | Target name shown in the recipe result |

Environment variables win over `state.json`: `ORCA_LAB_SSH_HOST`, `ORCA_LAB_SSH_USER`,
`ORCA_LAB_SSH_PORT`, `ORCA_LAB_IDENTITY_FILE`, `ORCA_LAB_JUMP_HOST`, `ORCA_LAB_REMOTE_BASE`,
`ORCA_LAB_REPO_URL`, `ORCA_LAB_PUSH_URL`, `ORCA_LAB_REPO_REF`, and `ORCA_LAB_LABEL`.

## Create and Destroy

`create.sh` bundles the current checkout on the desktop, ships the bundle over the LAN, clones it
on the environment host, and points `origin` back at `repoUrl`. The environment host therefore
never pulls the full history from GitHub and only depends on LAN bandwidth; workspaces can still
`git fetch` afterwards.

Each workspace gets its own directory, `<remoteBaseDir>/<recipe-id>-<instance-id>/repo`. The
destroy script removes that directory together with the worktrees it registered, and refuses to
run when the target path is not below `remoteBaseDir`.

## Environment Preparation

`scripts.setup` runs inside the workspace checkout and:

1. Uses `uv` to build `.venv-secure` in the checkout root from `requirements.txt` (the `base`
   profile, which includes pytest, ruff, and mypy). The name matches the `.venv-secure`
   convention in [Installation](installation.md), so the platform preflight finds it by default.
2. Keeps the download cache in `~/.cache/ai_quant_trade/cache`, shared across workspaces so a new
   one does not refetch every wheel.
3. Optionally installs the `zvec-grep` search helper. It is an optional knowledge-retrieval
   component; when it cannot be installed the workspace stays usable and the platform reports the
   reason.

Agents run the project with `.venv-secure/bin/python` and need no manual activation.

## Environment Host Prerequisites

| Item | Requirement |
| --- | --- |
| Git | Required |
| uv | Required, the repository ships `uv.lock` |
| Python | 3.12–3.14 |
| Node.js and npm | Optional, only for `zvec-grep`; the helper is skipped when the npm registry is unreachable |
| Coding agent CLI | `codex` or `claude`, already signed in on the host |
| GitHub credentials | The host itself needs write access to `pushUrl` |

Configure the host's GitHub credentials on the host, for example by running `gh auth login` in a
terminal on that host and then `gh auth setup-git`. Do not forward a desktop token into a remote
command, and never write one into `state.json` or a commit.

## Checks

The recipe wiring check is static and creates nothing:

```bash
orca vm recipe doctor ssh-lab --repo-path "$PWD" --json
```

The environment itself is checked on the environment host:

```bash
orca vm env doctor --path <checkout> --run-setup --json
```

Both commands print per-check results. Every `fail` must be fixed; every `warn` must be resolved
or explained. `ok: true` only means there is no `fail`, not that nothing is left over.

## Common Problems

| Symptom | Cause and fix |
| --- | --- |
| `git.push` fails asking for a username | The host's GitHub credential expired; run `gh auth login` on the host again |
| `setup.run` fails | Read the last error in the `--run-setup` output; a missing dependency, uv, or an unsupported Python version are the usual causes |
| `zvec-grep` is reported unavailable | It is optional and is skipped when the npm registry is unreachable; the rest keeps working |
| The host runs out of disk | Each workspace keeps about 1GB in `.venv-secure`; destroying the workspace releases it |
