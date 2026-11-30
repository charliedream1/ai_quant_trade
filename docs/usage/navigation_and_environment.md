# 统一入口与独立运行环境

Python 3.10–3.14 compatibility, conditional dependency pins and E-drive environment configuration are documented in [Python compatibility](python_compatibility.md). Use a current patch release (minimum 3.10.1); separate Qlib/image workers require 3.11 or later. [Langfuse monitoring](langfuse_monitoring.md) covers optional agent/model tracing.

2026-10-26更新。工作台仍采用Gradio，左侧九个一级入口在同一浏览器页面切换。较大的业务模块继续按需构建，浏览器最多保留三个模块实例。图50至59来自8894，图60至64来自本轮8895隔离mock服务实际操作；真实行情与模型验证另存验收报告。

## 现在到哪里找功能

2026-10-29更新：全局导航折叠入口已移到**左侧导航栏自身的右上角**，使用小箭头图标，不再放在顶部Logo左侧。悬停可看收起/展开说明，也可使用Enter或空格。宽屏收起为图标栏；窄窗口保留紧凑展开入口，按钮不会一并消失。折叠状态按浏览器保存，切换不重建右侧业务页面。

![左侧导航栏右上角的小图标](assets/screenshots/91-sidebar-toggle.jpg)

图91来自8891隔离mock服务的实际操作，页面中的日历缺失为该测试环境状态；截图用于说明按钮位置，不表示实际账户风险。原有顶部Logo、项目链接和AI工作台内部工作栏的折叠操作保持各自职责。

| 要做的事 | 当前入口 | 旧入口的处理 |
| --- | --- | --- |
| 查研报、论文并入库 | 知识与资料 → 研报与论文 | 原研报论文入口及旧链接映射到对应研报/论文子页 |
| 带引用的AI问答 | 知识与资料 → AI问答 | AI中的问答提供快捷入口，共用会话、范围和引用 |
| 看历史模板或Skill报告 | 知识与资料 → 报告库 | 显示实际来源与状态；Skill生成继续在智能洞察 |
| 因子研究、监控与Qlib对照 | 策略构建 → 因子研究与监控 | 市场研究的旧因子链接转到同一页面 |
| 拖拽组合规则、模型和风控 | 策略构建 → 图形策略工坊 | 图形工坊是策略构建的默认视图，策略管理也有明显快捷入口 |
| 查ETF池和快照 | 策略构建 → ETF研究 | 已补入左侧导航，无需另开窗口寻找 |
| 核对回测结果 | 策略仿真 → 回测与模拟 | 一键回测状态可携带任务ID打开同一结果视图 |
| 做回测、模拟或实盘归因 | 策略仿真 → 运行归因 | 实盘归因与AI闭环入口跳到同一工作区，账本与来源分开 |
| 完整配置任务、模型、MCP和Skill | 系统管理 | AI侧保留查看、运行、开关和配置捷径，避免两套完整编辑器 |

![九个一级入口与合并资料页](assets/screenshots/50-merged-library.jpg)

图50：研报、论文、资料及问答归入“知识与资料”，继续通过顶部子页区分操作。旧论文链接会选择论文子页。

## RAG会话与资料管理

先在“资料库”上传文件或保存笔记，再进入“AI问答”选择范围、模型和引用数量。回答与引用片段一起显示；模型不可用时保留检索结果及失败状态。会话ID可以恢复，切到资料库再返回不会新建会话。

![共用的RAG会话与引用](assets/screenshots/51-shared-rag.jpg)

图51：隔离资料用于验证引用和会话保留；不把测试回答当成投资结论。上传、分类和远程源的完整编辑保留在知识与资料，AI工作台提供直达链接。

报告库统一浏览Skill和旧版模板报告。选择报告后可查看实际状态、过程及HTML；旧模板明确标注历史演示来源，不能当成真实模型推理。生成新的市场复盘或个股报告，点击报告库中的Skill生成链接。

![统一报告库与明确来源](assets/screenshots/59-report-library.jpg)

图59：实际打开隔离环境的旧版模板记录；来源提示明确，不表示新调用了LLM。Skill的HTML、过程及下载保留原任务状态。

<a id="report-library-navigation"></a>

## 报告筛选与独立窗口

进入“知识与资料 → 报告库”时自动读取一次目录；切换其他子页再回来保留选择，不自动重扫。需要最新结果时点“刷新报告库”，仍在筛选结果中的选择继续保留。可按来源、执行状态和标题/任务关键词筛选；同名报告通过任务标识区分。生成报告仍需进入智能洞察明确点击任务，浏览和筛选不调用模型。

![自动加载和筛选报告](assets/screenshots/62-report-library-filter.jpg)

图62：本轮实际Gradio界面，展示明确标注的隔离验收样本；不是一次新模型生成。选择后点“打开报告”读取实际过程及HTML。

![缺失文件时的报告状态](assets/screenshots/63-report-missing-artifact.jpg)

图63：HTML缺失时保留原任务状态，并说明当前不能预览或下载；没有过程文件也会如实说明。异常历史记录不会阻断其他有效报告，缺文件不能视为成功验收。

顶部右侧“在新窗口打开当前模块”保留当前子页、已有任务/账户及冻结版本定位。普通导航不会把回测任务带到ETF或系统配置；前后退恢复对应目标，重复定位不会覆盖已编辑的同一字段。打开任务链接只读取既有任务，不重新运行回测。

![独立窗口仍在ETF研究](assets/screenshots/60-standalone-etf.jpg)

图60：同一服务的独立模块窗口仍显示ETF池，不再回到图形工坊默认页。

![独立窗口恢复冻结版本](assets/screenshots/61-standalone-frozen-graph.jpg)

图61：冻结图形的版本参数随窗口保留。修改草稿、应用和重新发布仍是独立操作，打开窗口不会改写冻结版本。

## 因子、图形和ETF

![统一的因子监控入口](assets/screenshots/52-unified-factor.jpg)

图52：同一页面选择股票池、观察日期及内置/Qlib后端，保留真实阶段、覆盖率、滚动分析和原始证据。画布中的因子研究节点仍用于策略内部编排。

![ETF二级导航](assets/screenshots/53-etf-navigation.jpg)

图53：ETF已在策略构建菜单中直接可达；请核对数据来源，mock快照只用于操作演示。

![图形策略工坊与全屏画布](assets/screenshots/54-graph-entry.jpg)

图54：支持拖入组件、连线、上下游聚焦和子策略层级。修改计算结构后仍需应用、校验和发布；保存布局只改变显示位置。更多步骤见[策略工坊指南](strategy_composition.md)。

## 配置与运行结果

![AI配置捷径与统一编辑位置](assets/screenshots/55-shared-configuration.jpg)

图55：AI侧可以测试、启停和调用MCP；完整新增与编辑在系统管理。Skill登记和持久参数配置同理，当前会话仍可保留。

![携带任务ID打开统一回测结果](assets/screenshots/56-shared-task-results.jpg)

图56：结果使用原任务ID、参数和费用快照，不重新提交回测。直接链接带task_id时会自动读取该任务。费用操作见[交易成本指南](backtest_execution.md)。

![统一运行归因](assets/screenshots/57-shared-analysis.jpg)

图57：实盘入口会选择真实交易观测来源；回测任务、模拟账户和实盘运行ID分别填写，不能混用。生成快照与保存分析均需显式操作，不会因页面跳转自动下单。

![暗色导航](assets/screenshots/58-dark-navigation.jpg)

图58：亮暗主题和导航收起仍可用；课程、产品帮助及证券资源池保持独立入口。

## 使用新的独立环境

图片附件另使用`.venv-image-secure`，安装与限制见[环境安装](installation.md)。常规启动已自动预检，以下手工命令用于查看完整诊断；默认严格检查失败会停止启动。

推荐基线为Python3.11+。项目内`.venv-secure`验证Web、开发工具及CPU模型；`.venv-qlib-secure`负责独立Qlib信号工作进程。两个环境都不继承外部Conda包，旧环境仍保留。名称不代表没有剩余漏洞，安全边界见下节。

Windows在项目根目录启动：

```powershell
.venv-secure/Scripts/python.exe -B egs/entrypoints/check_runtime.py --role models
.venv-qlib-secure/Scripts/python.exe -B egs/entrypoints/check_runtime.py --role qlib
.venv-secure/Scripts/python.exe -B start.py --host 127.0.0.1 --port 8000
```

Linux对应使用`.venv-secure/bin/python`和`.venv-qlib-secure/bin/python`。预检核对解释器、基础包继承、安装来源和声明版本；不安装或删除任何内容。Web可使用`--role web`检查基础能力。

安装与锁文件复现见[环境安装](installation.md)。模型库在需要训练时加载，Qlib信号采用独立进程；完整QlibWorkflow仍需另配provider和qrun，信号对照成功不代表完整Workflow训练成功。

## 当前安全边界

依赖隔离后，Web/模型环境仍有1包37条记录，剩余包为Pillow12.3.0：Gradio6.16及当前稳定上游要求Pillow<13，而相关修复在13。图片业务入口已改用独立Pillow13校验，不能据此删除主环境的告警；没有强装版本、忽略告警或修改第三方源码。各环境实际审计结果见本轮验收报告。

新环境保留在项目目录，切换前按预检和使用流程核对。测试验收在Windows进行；锁文件包含平台条件，Linux实机仍需执行相同回归。
