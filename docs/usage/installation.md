# 依赖安装与环境复现

软件包安装、可编辑开发及工作区选择见 [Python 软件包安装指南](python_package.md)。

可在独立的 Conda 环境中通过 PyCharm 直接启动。两种模式均检查 Python 支持范围和应用依赖是否齐备。默认的 `ALL_IN_ONE_RUNTIME_MODE=non-strict` 将版本及来源差异记录为警告，`strict` 要求版本和安装来源符合声明。构建工具的版本差异只影响诊断提示。 [运行环境与工作台](runtime_and_workspace.md)

## 新检出的快速配置 {#fresh-clone-bootstrap}

第一次检出项目时，可运行初始化脚本。若有 E 盘，脚本会将虚拟环境、包缓存、临时文件及可选的 `.tools` 工具放在 E 盘，并生成激活脚本。凭据由使用者另行配置。

```powershell
py -3.11 scripts/setup_project.py --manager uv --profile base --install-zvec
# Run the activation command printed by the setup script.
```

PowerShell 可使用 `scripts/setup_project.ps1`，Linux 可运行 `bash scripts/setup_project.sh`。将 `--manager uv` 换成 `--manager pip` 可用 pip 安装相同的固定版本。可选配置包括 `base`、`models`、`llm`、`channels`、`observability`、`docs` 和 `development`。各配置定义在 `scripts/setup_project.py`。生成的 `runtime.env` 记录所用路径。

手动安装时，先在 E 盘创建虚拟环境，再运行 `python -m pip install -r requirements.txt`。也可运行 `uv pip install --python <E-drive-environment-python> -r requirements.txt` 或使用初始化脚本。使用 LiteLLM 时可安装 `requirements-llm.txt` 或选择 `llm` 配置。直接依赖使用 `==` 固定版本，由解释器标记为 Python 3.10 至 3.14 选择已验证的版本。

使用消息网关时安装 `egs/requirements/channels.txt`。Python 3.10.1 至 3.14 的已验证依赖也可从 `egs/requirements/channels.lock.txt` 安装。完成安装后，可按需要配置账号并启用网关。

Python 最低支持 3.10.1，建议使用对应版本的最新补丁。独立的 Qlib 与图片工作进程需要 Python 3.11 或更高版本。解释器、条件依赖、E 盘配置及智能体追踪见下列指南。 [Python 版本兼容](python_compatibility.md) · [Langfuse 监控](langfuse_monitoring.md)

Codex、Qoder、TRAE以及WorkBuddy/CodeBuddy的独立安装、登录、E盘路径和项目接入区别，见[AI CLI安装与接入](cli_installation.md)。这些工具不属于Python requirements，也不要求全部安装。

2026-10-26更新。推荐Python3.11+；本轮在Windows/Python3.11.14验证。Web与CPU模型使用项目内独立环境，Qlib信号分析使用另一套环境，均不继承Conda基础包。旧环境保留用于复现，不能将环境名或安装成功等同于安全验收。

## 已验证的环境与文件

| 文件/目录 | 用途 |
| --- | --- |
| `pyproject.toml`、`requirements.txt` | 固定基础直接依赖；requirements另含常用质量工具 |
| `requirements-models.txt` | LightGBM、XGBoost及CPU MLP所需直接依赖 |
| `uv.lock` | 包含传递依赖、平台条件及可选组的统一锁文件 |
| `egs/requirements/runtime.lock.txt` | Web基础运行依赖及哈希 |
| `egs/requirements/runtime-models.lock.txt` | Web与CPU模型组合依赖及哈希 |
| `egs/requirements/development.lock.txt` | 本轮实际测试的Web、模型及开发工具组合 |
| `egs/requirements/qlib.lock.txt` | 独立Qlib信号环境的传递依赖及哈希 |
| `egs/requirements/images.lock.txt` | Pillow13图片校验环境的传递依赖及哈希，与Web分开安装 |
| `.venv-secure`、`.venv-qlib-secure` | 本项目当前验收环境，不提交Git |
| `egs/config/operations/runtime_environments.yaml` | 角色、目录、版本和来源预检规则 |

Qlib使用Pandas3.1，Web使用Pandas2.3.3，分别安装；不要把两套清单直接混装。模型在拟合时加载，基础启动不强制安装Torch。CPU Torch来自PyTorch官方索引，导出锁文件包含索引和包哈希。

## 在 Windows 安装完整开发环境

在项目根目录执行。先确认所选Python符合上述兼容范围；已有Conda时，可先激活合适环境再创建项目虚拟环境。不要使用system-site-packages，也不要修改Conda中的包源码。

```powershell
python --version
python -m venv .venv-secure --without-pip
$env:UV_CACHE_DIR = (Join-Path (Get-Location) '.uvc')
$env:TEMP = (Join-Path (Get-Location) '.uvc/tmp')
$env:TMP = $env:TEMP
New-Item -ItemType Directory -Path $env:TEMP -Force
uv pip install --python .venv-secure/Scripts/python.exe pip==25.0.1 setuptools==84.1.0 wheel==0.46.2
uv pip install --python .venv-secure/Scripts/python.exe --index-strategy unsafe-best-match --require-hashes --no-build-isolation -r egs/requirements/development.lock.txt
.venv-secure/Scripts/python.exe -B -m pip check
.venv-secure/Scripts/python.exe -B egs/entrypoints/check_runtime.py --role models
.venv-secure/Scripts/python.exe -B start.py --host 127.0.0.1 --port 8000
```

这里的两个索引分别是PyPI与PyTorch官方CPU索引；严格使用锁文件哈希核对下载内容。不要添加未知第三方索引。旧式jsonpath源码包在Windows下可能因构建缓存路径过长失败，因此使用项目根下较短的.uvc，并先安装已验证构建工具。未修改jsonpath或其他包源码。

如果只需要基础Web或Web加模型，将development.lock.txt分别换成runtime.lock.txt或runtime-models.lock.txt。基础环境预检使用role web，模型组合使用role models；开发工具按需另装，不假设每个环境都包含pytest。

## Linux入口

目录布局一致，解释器位于bin下。使用同一哈希清单和平台条件：

```bash
python3 --version
python3 -m venv .venv-secure --without-pip
export UV_CACHE_DIR="$PWD/.uvc"
export TMPDIR="$PWD/.uvc/tmp"
mkdir -p "$TMPDIR"
uv pip install --python .venv-secure/bin/python pip==25.0.1 setuptools==84.1.0 wheel==0.46.2
uv pip install --python .venv-secure/bin/python --index-strategy unsafe-best-match --require-hashes --no-build-isolation -r egs/requirements/development.lock.txt
.venv-secure/bin/python -B -m pip check
.venv-secure/bin/python -B egs/entrypoints/check_runtime.py --role models
.venv-secure/bin/python -B start.py --host 127.0.0.1 --port 8000
```

Linux尚未做本轮实机验收，需在目标机器完成相同回归。Windows遇到二进制DLL缺失时，先检查对应架构的Visual C++运行时和包版本；不要把外部环境包复制进来掩盖缺失。

## 独立Qlib环境

Windows示例；Linux将Scripts/python.exe换成bin/python。

```powershell
python -m venv .venv-qlib-secure --without-pip
uv pip install --python .venv-qlib-secure/Scripts/python.exe pip==25.0.1 setuptools==84.1.0 wheel==0.46.2
uv pip install --python .venv-qlib-secure/Scripts/python.exe --require-hashes -r egs/requirements/qlib.lock.txt
.venv-qlib-secure/Scripts/python.exe -B -m pip check
.venv-qlib-secure/Scripts/python.exe -B egs/entrypoints/check_runtime.py --role qlib
```

因子监控默认使用egs/config/strategies/factor_monitor.yaml中的.venv-qlib-secure。可在.env中通过ALL_IN_ONE_QLIB_PYTHON指定项目内其他解释器；环境变量优先，不要忽略旧覆盖值。此环境真实验证了Qlib信号分析；原生Workflow另需provider、Workflow YAML与qrun，不能由信号测试推断已完成模型Workflow训练。

## 固定版本与安全审计

<a id="image-validation"></a>

### 独立图片校验环境

图片附件使用项目内的 `.venv-image-secure` 工作进程进行检查。文本附件可直接处理。图片工作进程的依赖缺失时，上传界面会提示配置错误。

```powershell
python -m venv .venv-image-secure --without-pip
uv pip install --python .venv-image-secure/Scripts/python.exe --require-hashes -r egs/requirements/images.lock.txt
.venv-image-secure/Scripts/python.exe -B egs/entrypoints/check_runtime.py --role image
.venv-image-secure/Scripts/python.exe -B -m pip check
```

Linux将创建命令中的python换为python3，解释器路径换为`.venv-image-secure/bin/python`。配置在`egs/config/models/image_validation.yaml`：JPEG/PNG/WebP真实格式必须与后缀一致，默认单帧、1600万像素、6400万解码字节，整批校验超时8秒；另受附件8文件/20MiB总量限制。不接受动画。校验程序每批启动一次，显式使用UTF-8。它是依赖及进程隔离，不是操作系统权限沙箱。

用 Python 3.11 或更高版本创建图片工作进程环境，并从 `egs/requirements/images.lock.txt` 安装依赖。Web 和图片工作进程使用各自的锁文件。

### 启动自动预检

`start.py`、`python -m src.main` 和 `aiquant system serve` 会在服务开始监听前检查运行环境。帮助命令和远程查询可以直接运行。规则位于 `egs/config/operations/runtime_environments.yaml`。Torch 适用于需要模型依赖的角色。

使用 `ALL_IN_ONE_RUNTIME_MODE=strict` 可严格核对版本和安装来源。通过 Conda 或 PyCharm 调试可使用默认的 `non-strict`，版本与来源差异记录为警告，旧别名 `warn` 仍可使用。缺少必需包、Python 版本不受支持或环境隔离无效时，两种模式均会阻止启动。使用 `ALL_IN_ONE_RUNTIME_ROLE=web|models` 选择启动角色。预检只读取当前环境信息。

### 审计结论的范围

Web 环境使用 Gradio 6.32.0。Python 3.11 至 3.14 使用包含上游图像解码安全修复的 Pillow 13.0.0。Python 3.10 使用 Pillow 12.3.0，仍受已发布安全公告影响。生产环境或处理不可信图片时，请使用 Python 3.11 或更高版本。 [访问控制与依赖说明](access_and_execution.md)

每次调整版本后都应运行pip check、pip-audit和对应功能回归；修改直接依赖时同时更新pyproject、requirements和锁文件。仅修改文本清单不会改变服务实际加载的版本，可用check_runtime检查解释器、版本、来源和基础包继承。

`uv sync --frozen`按项目环境管理规则执行；如需指定当前验收目录，可设置UV_PROJECT_ENVIRONMENT=.venv-secure，并显式选择llm/models/dev。使用LiteLLM时选择llm扩展；旧tdx扩展与llm因HTTPX约束互斥，分别使用安装环境，不执行--all-extras。字段及边界见[模型接口指南](model_interfaces.md)。同步可能移除锁文件外的包，执行前明确目标环境；旧环境仍需按项目规范确认后才能删除。

## 文档站独立环境

公开Material文档使用`.venv-docs`和根`requirements-docs.txt`，应用内轻量帮助使用业务环境的MkDocs与`mkdocs.platform.yml`。两套配置的安装、输出和发布步骤见[文档发布](documentation_publish.md)，不要沿用“根配置无需主题插件”的旧说明。

## 可选能力

TDX与观测仍为可选组，默认不启用；不要将本轮验证扩展为对所有可选能力的生产承诺。TDX历史依赖对HTTPX有约束，统一锁文件保留兼容解，当前固定版本已进入Web测试。

模型、Qlib和开发工具的环境不是用户业务数据目录。数据库、报告、模型产物和密钥分别按[配置说明](configuration.md)保存；运行服务时保留.env与.env的既有优先级。Parlant继续按原项目本地源码加载，不通过pip安装。

页面入口与配图见[统一入口指南](navigation_and_environment.md)，当前系统边界见[风险说明](risk.md)。
