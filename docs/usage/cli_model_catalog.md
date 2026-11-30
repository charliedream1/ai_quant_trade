# 命令行模型与计费

工作台、悬浮助手、页面报告、关系图谱及专项研究使用同一套命令行工具名称与模型目录。切换工具会清除上一次的模型选项并查询新目录。点击「刷新模型」可立即更新。查询目录不会发送生成请求，离开页面会取消该页仍在进行的查询。

按北京时间，每种工具及配置每天自动查询一次。同一配置下的工作台、悬浮助手、其他窗口及后端重启会复用当天缓存。配置或账号变化后可手动刷新。同一时间的重复查询会合并。若查询失败，界面会保留最近成功的目录并标出原始刷新时间。当天查询失败也会缓存，手动刷新可立即重试。取消查询不会记录为失败。

模型名称与详情会显示提供方报告的免费资格、积分倍率、套餐及按用量收费信息。「价格未知」表示当前目录缺少可验证的费率。实际收费仍以提供方和当前账号权益为准。默认路由、手动输入的模型和 API 配置也可能缺少价格。

| 工具 | 发现方式 | 计费依据 |
| --- | --- | --- |
| Codex | 应用服务初始化及 `model/list` | 以提供方给出的费率为准，目录本身无法确定 ChatGPT 套餐或 API 账单 |
| Qoder | 由配置的命令行工具执行 `--list-models` | `price_factor` 为积分倍率，任务费用还取决于实际用量 |
| TRAE 和 CodeBuddy | 使用已配置的目录文件 | 仅展示目录明确提供的计费信息 |
| WorkBuddy | 读取本地桌面产品目录 | 根据目录的积分倍率标注价格，明确为零的模型显示免费 |

同系列模型集中显示。免费模型靠前，可比较的积分倍率或按量费率按单位及币种从低到高排序，价格未知的模型放在最后。发送仍使用原始模型标识。思考强度取工具和模型都支持的选项。刷新后，原模型仍在目录中时会保留选择。

WorkBuddy 需要桌面登录配置和明确的模型选择，支持文本对话、基于当前数据的页面报告及关系研究。图片请选用支持图像的后端。各研究页面按其权限策略列出可用后端。「策略管理」中的「模拟 CLI」用于体验样例流程及查看本地产物。

## 配置 {#configuration}

`egs/config/ui/cli_catalog.yaml` 配置超时、大小限制、缓存时区及界面文案。元数据查询默认超时 12 秒。缓存位于数据目录下的 `cli_profiles/model_catalogs`，保存经过筛选及脱敏的模型字段和配置指纹。请将运行时数据放在私有目录。只读目录可以查询，但持久化缓存需要写入权限。 [命令行工具安装与接入](cli_installation.md)

缺少已验证的非交互发现命令时，可在本地 `.env` 指定 UTF-8 JSON 目录文件。支持以下变量。

- `ALL_IN_ONE_CODEX_MODEL_CATALOG`
- `ALL_IN_ONE_QODER_MODEL_CATALOG`
- `ALL_IN_ONE_TRAE_MODEL_CATALOG`
- `ALL_IN_ONE_CODEBUDDY_MODEL_CATALOG`
- `ALL_IN_ONE_WORKBUDDY_PRODUCT`

WorkBuddy 轮换产品缓存后，目录查询和实际运行使用配置目录中最新可读的模型目录。切换账号或重开桌面应用后，可刷新模型。账号文件、安装路径和凭据留在本地。

JSON 须包含 `models` 数组，每项须有 `id` 或 `model`。可提供 `name`、`enabled`、`hidden`、`reasoning_efforts` 和计费字段。免费可用布尔字段 `free` 或 `is_free` 表示，积分可用非负数 `price_factor` 表示，`billing_type` 可填 `subscription` 或 `tokens`。按量计费字段为 `pricing.input`、`pricing.output`、`pricing.currency`（USD、CNY 或 EUR）和 `pricing.unit`（`per_million_tokens` 或 `per_thousand_tokens`）。

## 验证与来源 {#validation-and-sources}

本地 Codex 元数据接口曾返回九个模型，Qoder 查询超时并显示发现失败。回归测试覆盖计费说明、手动刷新、丢弃迟到响应、思考强度及工作台和悬浮助手两处入口。当前账号的可用模型及价格可查阅对应提供方。 [Codex 应用服务](https://developers.openai.com/codex/app-server/) · [Codex 价格](https://chatgpt.com/codex/pricing/) · [Qoder 模型与积分](https://docs.qoder.com/cli/model) · [CodeBuddy 命令](https://www.codebuddy.ai/docs/cli/slash-commands)
