# 每工作区环境（Orca Per-Workspace Environment）

本仓库自带一份 Orca 的 `environmentRecipes` 配方，使每个 Orca 工作区都跑在一台独立的一次性 Linux 检出上，而不是共用同一份目录。配方使用 SSH 模式：创建脚本在一台常开主机上准备检出，Orca 通过 SSH 中继接入该主机，再由 `scripts.setup` 在工作区检出内准备项目环境。

## 组成

| 文件 | 作用 |
| --- | --- |
| `orca.yaml` | 声明 `scripts.setup` 与 `environmentRecipes`（配方 id、创建与销毁脚本、超时） |
| `scripts/orca-vm/create.sh` | 在环境主机准备检出，输出唯一的配方结果 JSON |
| `scripts/orca-vm/destroy.sh` | 读取生命周期载荷，删除该工作区的检出目录 |
| `scripts/orca-vm/setup.sh` | 工作区检出内的环境准备入口，由 `scripts.setup` 调用 |
| `scripts/orca-vm/lib.sh` | 公共取值与 SSH 辅助函数 |
| `scripts/orca-vm/state.example.json` | 机器相关配置的样例 |
| `scripts/orca-vm/state.json` | 本机真实配置，已被 `.gitignore` 忽略，不随仓库分发 |

## 主机侧配置

复制样例并填写本机信息。该文件只保存非机密接线，不保存任何密钥。

```bash
cp scripts/orca-vm/state.example.json scripts/orca-vm/state.json
```

| 键 | 含义 |
| --- | --- |
| `sshHost` / `sshPort` / `sshUser` | 环境主机的地址、端口与登录用户 |
| `identityFile` | 桌面侧私钥路径，留空则使用 SSH 默认查找 |
| `jumpHost` | 跳板机（`user@host`），与 `proxyCommand` 二选一 |
| `remoteBaseDir` | 每个工作区目录的父目录，所有检出都建在它下面 |
| `repoUrl` | 克隆来源 |
| `pushUrl` | 推送目标，留空表示不设置单独的推送地址 |
| `repoRef` | 检出的基准分支 |
| `label` | 配方结果中显示的目标名 |

同名环境变量优先于 `state.json`：`ORCA_LAB_SSH_HOST`、`ORCA_LAB_SSH_USER`、`ORCA_LAB_SSH_PORT`、`ORCA_LAB_IDENTITY_FILE`、`ORCA_LAB_JUMP_HOST`、`ORCA_LAB_REMOTE_BASE`、`ORCA_LAB_REPO_URL`、`ORCA_LAB_PUSH_URL`、`ORCA_LAB_REPO_REF`、`ORCA_LAB_LABEL`。

## 创建与销毁

`create.sh` 先在桌面侧把当前检出打成 `git bundle`，再经局域网送到环境主机上克隆，最后把 `origin` 指回 `repoUrl`。这样环境主机不必从 GitHub 拉取完整历史，克隆只依赖内网带宽；之后工作区仍可正常 `git fetch`。

每个工作区得到一个独立目录：`<remoteBaseDir>/<recipe-id>-<instance-id>/repo`。销毁时 `destroy.sh` 只删除该目录，并连带清理它注册的工作树；目标路径不在 `remoteBaseDir` 之下时脚本直接拒绝执行。

## 环境准备

`scripts.setup` 在工作区检出内运行，依次完成：

1. 用 `uv` 在检出根目录建立 `.venv-secure`，安装 `requirements.txt`（`base` 配置，含 pytest、ruff、mypy 等常用质量工具）。这与[环境安装](installation.md)推荐的 `.venv-secure` 命名一致，平台预检可按默认规则找到它。
2. 下载缓存放在 `~/.cache/ai_quant_trade/cache`，多个工作区共用，新工作区无需重复下载全部轮子。
3. 可选安装 `zvec-grep` 检索助手。`zvec-grep` 只是知识检索的可选组件，装不上时工作区仍然可用，平台会给出明确提示。

因此 agent 在工作区里使用 `.venv-secure/bin/python` 即可运行本项目，无需再手工激活虚拟环境。

## 环境主机前置条件

| 项目 | 要求 |
| --- | --- |
| Git | 必需 |
| uv | 必需，仓库带 `uv.lock` |
| Python | 3.12–3.14 |
| Node.js 与 npm | 可选，仅用于 `zvec-grep`；npm 源不可达时该助手会被跳过 |
| 编码助手 CLI | `codex` 或 `claude` 至少一个，并在主机上已登录 |
| GitHub 凭据 | 主机自身需有对 `pushUrl` 的写权限 |

主机上的 GitHub 凭据需要在主机上单独配置，例如在主机自己的终端里执行 `gh auth login`，再执行 `gh auth setup-git`。不要把桌面上的令牌转发到远端命令里，也不要写进 `state.json` 或提交进仓库。

## 检查

配方接线是静态检查，不创建任何资源：

```bash
orca vm recipe doctor ssh-lab --repo-path "$PWD" --json
```

环境本身需要在环境主机上检查：

```bash
orca vm env doctor --path <检出目录> --run-setup --json
```

两条命令都会输出逐项检查结果。`fail` 必须修掉；`warn` 需要处理或说明原因——`ok: true` 只说明没有 `fail`，不代表没有遗留问题。

## 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| `git.push` 失败，提示无法读取用户名 | 主机上的 GitHub 凭据失效，在主机上重新 `gh auth login` |
| `setup.run` 失败 | 先看 `--run-setup` 输出的最后一段错误；依赖缺失时 `uv` 与 Python 版本范围最常见 |
| 提示 `zvec-grep` 不可用 | 可选组件，npm 源不可达时会被跳过，不影响其余功能 |
| 主机磁盘吃紧 | 每个工作区一份 `.venv-secure` 约 1GB，销毁工作区即释放 |
