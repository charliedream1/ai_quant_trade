<div align="center">

<img src=".README_images/LOGO_NEW.png" width="260" height="270" alt="AIクォンツトレーディングボット" />

# 🤖 AIクォンツトレーディングボット

**ワンストップAIクォンツトレーディングプラットフォーム · 学習・シミュレーションから実運用まで**

[**中文版**](README_ZH.md) | [**ENGLISH VERSION**](README.md)

[GitHub Pages ドキュメント](https://charliedream1.github.io/ai_quant_trade/) · [セルフホスト版ドキュメント](https://37n0wjaom1fg3d3i6wm.traesite.cn/)

[![License](https://img.shields.io/badge/License-Apache%202.0-brightgreen.svg)](https://opensource.org/licenses/Apache-2.0)
[![Python-Version](https://img.shields.io/badge/Python-3.12%E2%80%933.14%20Workspace-brightgreen)](https://github.com/charliedream1/ai_quant_trade)
[![Stars](https://img.shields.io/github/stars/charliedream1/ai_quant_trade?style=social)](https://github.com/charliedream1/ai_quant_trade)

<p>
  <sub>👇 WeChat公式アカウントをフォロー · ナレッジプラネットに参加して、さらに多くの実践コンテンツと動画チュートリアルを入手</sub>
</p>

<a href="https://t.zsxq.com/dHt9l" title="AI智投星球">
  <img src=".README_images/quant_qrcode.jpg" width="200" alt="AI智投星球" />
</a>
&nbsp;&nbsp;&nbsp;&nbsp;
<img src=".README_images/公众号链接.png" width="200" alt="WeChat公式アカウント" />

</div>

---

## 📑 目次

- [1. ✨ コアハイライト](#1--コアハイライト)
- [2. 🔥 新機能](#2--新機能)
- [3. 🧩 統合クオンツワークスペース（`src`）](#integrated-workspace)
- [4. 📖 紹介](#4--紹介)
- [5. 🌟 awesome_projects（重点推薦）](#5--awesome_projects重点推薦)
- [6. 🚀 クイック_START](#6--クイック_start)
- [7. 📊 ローカル量化戦略](#7--ローカル量化戦略)
- [8. 💰 実取引](#8--実取引)
- [9. 🛠️ 補助トレーディングツール](#9--補助トレーディングツール)
- [10. ⛏️ アルファ発掘](#10--アルファ発掘)
- [11. 💾 データ処理](#11--データ処理)
- [12. 📝 テキスト分析](#12--テキスト分析)
- [13. 🤖 大規模モデル応用](#13--大規模モデル応用)
- [14. 📚 プログラミングおよびAI基礎知識](#14--プログラミングおよびai基礎知識)
- [15. 🌐 オンライン投研プラットフォーム](#15--オンライン投研プラットフォーム)
- [16. 📖 量化リソースコレクション](#16--量化リソースコレクション)
- [17. 🎁 付属リソース](#17--付属リソース)
- [18. 💖 ご支援のお願い](#18--ご支援のお願い)
- [19. 💬 ディスカッション](#19--ディスカッション)
- [20. 🐛 テクニカルサポート](#20--テクニカルサポート)
- [21. ❓ よくある質問](#21--よくある質問)
- [22. 📄 引用](#22--引用)

---

## 1. ✨ コアハイライト

| 🎯 ポジショニング | 📌 説明 |
|:---:|:---|
| 🏦 **ワンストッププラットフォーム** | 学習・シミュレーションから実運用まで、全工程をカバー |
| 📈 **多様な戦略** | 大規模モデル、アルファ発掘、伝統的戦略、機械学習、深層学習、強化学習、グラフネットワーク、高頻度取引 |
| 📚 **リソース集約** | Web全体のリソース集約、実戦ケース、論文解説、コード実装 |
| 🛠️ **補助ツール** | 板監視、銘柄推薦など実用的なトレーディングツール |
| 🌍 **マルチマーケット対応** | 株式、投資信託、暗号通貨など複数の市場をカバー |
| 🚀 **実運用デプロイ** | Python/C++/CPU/GPUなど複数のデプロイ方法をサポート |

---

## 2. 🔥 新機能

| **日時** | **機能** |
|:---|:---|
| 2026.11 | [**Responsive workspace navigation**](docs/usage/page_navigation.md): cancel obsolete reads, graphs and previews while retaining drafts, shared readers and independent backtests. |
| 2026.11.05 | [**Python compatibility and Langfuse monitoring**](docs/usage/python_compatibility.md): Conditional dependency pins and Python compatibility; [agent/model/tool observations](docs/usage/langfuse_monitoring.md), metadata-only defaults, safe exporter failure handling and [page navigation cancellation](docs/usage/page_navigation.md). |
| 2026.11.06 | [**Messaging channels and remote control**](docs/usage/messaging_channels.md): Feishu/Lark, WeChat iLink and WeCom bindings, durable notifications, authorized confirmations and bounded task actions. |
| 2026.11.06 | [**SAG knowledge and document Q&A**](docs/usage/sag_knowledge_qa.md): optional SAG retrieval, isolated single-document questions, JEV/vector/standard rerank alternatives and explicit fallback traces. |
| 2026.11.04 | [**Extended strategy recipes and sources**](docs/usage/strategy_extensions.md): cross-asset/sector ETF allocation, dated financial factors, benchmark-relative enhancement and historical evidence/accounting; [methods and references](docs/principles/strategy_methods.md); [real backtest findings and limits](docs/usage/strategy_backtest_validation.md). |
| 2026.11.03 | [**Macroeconomics and corporate fundamentals**](docs/usage/economic_analysis.md): Chinese macroeconomic trends, A-share financial statements, accounting metrics, peer comparisons and optional evidence-backed model reports. |
| 2026.11.03 | [**Model SDKs and shared RPM controls**](docs/usage/model_interfaces.md): selectable OpenAI/LiteLLM backends, shared request quotas, concurrency limits and unified retries. |
| 2026.11.02 | [**File-based knowledge libraries**](docs/usage/knowledge.md): named libraries, Markdown heading chunks, multi-round keyword retrieval with zvec-grep, session attachments, source previews and report/paper downloads. |
| 2026.11.01 | 🆕 [**統合クオンツリサーチワークスペース**](docs/usage/workspace.md)：Gradioアプリ内で資産概要、市場調査、戦略グラフ、コスト付きバックテスト、AI会話と引用付き知識Q&Aを利用。 |
| 2026.10.31 | [**実行管理と研究記録**](docs/usage/access_and_execution.md)：カスタムソースのレビュー、固定パラメーター、処理状態、RAG引用、文書閲覧とMarkdown編集。 |
| 2026.10.29 | [**Agent API/CLI and eleven research Skills**](docs/usage/agent_cli_skills.md), including optional [evidence-grounded company graphs](docs/usage/model_stock_relationships.md), actual process traces and capability checks. |
| 2026.10.28 | [**強気/弱気の議論とチーム競争**](docs/usage/agent_strategies.md)、[Alpha・テーマ・レジーム研究](docs/usage/alpha_mining.md)。 |
| 2026.10.24 | [**戦略グラフワークショップ**](docs/usage/strategy_composition.md)：段階選別、並列採点、ファクター/モデルとPortfolio/Riskの組み合わせ。 |
| 2026.07.25 | 🆕 [**「サボり株取引」神器 V2：モジュラー板監視システム + 警報モニタリング + K線チャート + マルチソースフォールバック**](egs_aide/excel_stock_monitor/v2) |

<details>
<summary>📂 <b>2025年の更新</b></summary>

| **日時** | **機能** |
|:---|:---|
| 2025.08.09 | 🆕 [**推論型株価予測大規模モデル訓練チュートリアル（予測精度20%向上、解釈可能）**](egs_courses/01_推理型股价预测大模型训练教程.md) |
| 2025.05.17 | 🆕 [**Unsloth推論型株価予測大規模モデル（コードは本リポジトリ、詳細ガイド+モデルはプラネットにて）**](egs_llm/a01_train/a01_unsloth_stock_forcaster) |
| 2025.01.03 | [**大規模モデル金融市場分析（動画チュートリアルはプラネットまたはWeChatアカウントにて）**](egs_llm/b01_app/a01_hot_topic_report/v1_proto_internet) |

</details>

<details>
<summary>📂 <b>2023年の更新</b></summary>

| **日時** | **機能** |
|:---|:---|
| 2023.04.09 | [**StructBERT市場感情分析**](https://github.com/charliedream1/ai_quant_trade/tree/master/egs_fin_nlp/emotion_analysis/01_StructBert_Binary_Class) |
| 2023.03.28 | [**強化学習マルチ銘柄取引：年率収益53%**](https://github.com/charliedream1/ai_quant_trade/tree/master/egs_trade/rl/a002_finRL_tutorial/a01_Stock_NeurIPS2018) |
| 2023.02.28 | [**機械学習による5000アルファ自動発掘と株価トレンド予測**](https://github.com/charliedream1/ai_quant_trade/tree/master/egs_alpha/auto_alpha/tsfresh) |
| 2023.02.05 | [**EXCELで板を見る**](https://github.com/charliedream1/ai_quant_trade/tree/master/egs_aide/%E7%9C%8B%E7%9B%98%E7%A5%9E%E5%99%A8/v1) |
| 2023.01.01 | [**ローカル深層強化学習戦略**](https://github.com/charliedream1/ai_quant_trade/tree/master/egs_trade/rl/a001_proto_sb3) |

</details>

<details>
<summary>📂 <b>2022年の更新</b></summary>

| **日時** | **機能** |
|:---|:---|
| 2022.11.07 | [**Windローカル実取引シミュレーション**](https://github.com/charliedream1/ai_quant_trade/tree/master/egs_trade/real_bid_simulate/wind) |
| 2022.08.03 | [**基本バックテストフレームワーク + ダブル移動平均戦略**](https://github.com/charliedream1/ai_quant_trade/tree/master/egs_trade/vanilla/double_ma) |

</details>

---

<a id="integrated-workspace"></a>

## 3. 🧩 統合クオンツワークスペース（`src`）

新しい[`src/`](src)は実行可能なリサーチアプリケーションです。モジュール化した**Gradio画面**、共通の**REST APIとCLI**で、市場調査、戦略構築、バックテスト、AI会話、ローカル知識を一つのプロジェクトにつなぎます。従来の`egs_*/`サンプルは独立して利用できます。

[**ワークスペース利用ガイド**](docs/usage/workspace.md) · [**導入手順**](docs/usage/installation.md) · [**クイックスタート**](docs/usage/quick_start.md) · [**仕組みと設計原理**](docs/principles/README.md) · [**CLI**](docs/usage/cli.md)

詳細ガイドは現在中国語が中心です。日本語READMEは機能の概要と各ガイドへの入口を提供します。文書サイトの英語表示では、新しい未翻訳ページに中国語のフォールバックを使用します。

| 機能 | できること |
| --- | --- |
| 概要と市場調査 | 資産・NAV・配分・保有統計、ニュース、セクター/個別銘柄、ファクターモニタリングと関連情報の根拠を確認。 |
| 戦略と小型モデル | ルール、ETF/業種ローテーション、LightGBM/XGBoostランキング、CPU用MLPを利用し、YAMLパラメーターを確認・固定。 |
| グラフ構成とリスク管理 | ルール→モデル→Agentの段階選別、並列投票/採点、Portfolio配分とRisk部品を組み合わせ、ノードの前後関係を確認。 |
| バックテストとシミュレーション | 期間、手数料・税・スリッページなどの仮定を設定し、NAV、ドローダウン、約定、寄与度と固定パラメーターを確認。 |
| Alphaと複数Agent | 仮説→実装→評価、テーマ/市場レジーム実験、強気/弱気の議論、チーム競争を根拠・予算・レビュー条件とともに実行。 |
| AI・CLI・Skill | プロジェクト会話、添付、Enter送信、バックエンド/権限/モデル/思考設定。API/Codex/Qoder/TRAE/CodeBuddyはインストール・認証・役割の要件に応じて利用。 |
| 知識とファイル | 引用付きローカルRAG、HTML/Office/PDFのプレビュー、Markdown編集と過去レポートの閲覧。 |
| 学習と運用 | 章ごとのクオンツ基礎、定期タスク、MCP/Skill管理、通知と実行状態の確認。 |

### 操作を見る

**一つのページで切り替え**：資産概要→市場調査→ETF→学習→ナビゲーションを折りたたむ。

![ワークスペースのナビゲーションと資産概要](.README_images/workspace/en/navigation.gif)

**戦略グラフとバックテスト**：プリセット読込、ノード選択/ドラッグ、バックテスト設定、結果と固定パラメーターを確認。

![戦略グラフとバックテスト結果](.README_images/workspace/en/strategy-backtest.gif)

**AIと知識の引用**：ファイルを添付してEnter送信、実行状態とRAGの引用を確認し、Skillレポートの操作画面へ移動。

![AI会話、添付と知識の引用](.README_images/workspace/en/ai-knowledge.gif)

日本語版と英語版READMEでは、英語UIの実操作画面と英語字幕を共用しています。

これらは隔離環境で実際に操作した画面です。市場データと会話応答は明示的な**mock**で、Skillパネルを開くだけではレポートを実行しません。投資成果、有料モデル/CLIの実行成功を証明するものではありません。[記録の出所](.README_images/workspace/README.md)。

### コードの役割と起動

| ディレクトリ | 役割 |
| --- | --- |
| [`src/frontend`](src/frontend)、[`src/api`](src/api)、[`src/cli`](src/cli) | Gradio、REST/WebSocket、共通サービスを使うCLI。 |
| [`src/strategy`](src/strategy)、[`src/engine`](src/engine)、[`src/portfolio`](src/portfolio)、[`src/risk`](src/risk) | 戦略ポート、グラフ構成、執行台帳、配分とリスク。 |
| [`src/agent`](src/agent)、[`src/alpha_mining`](src/alpha_mining)、[`src/agent_strategies`](src/agent_strategies)、[`src/skills`](src/skills) | モデル/CLI提供、リサーチの編成、ネイティブSkill。 |
| [`src/data`](src/data)、[`src/documents`](src/documents), [`src/knowledge`](src/knowledge)、[`src/integration`](src/integration) | 市場データ、文書/知識とMCP連携。 |
| [`src/core`](src/core)、[`src/scheduler`](src/scheduler)、[`src/notifications`](src/notifications) | 設定、ストレージ、アクセス/実行の基盤、タスクと通知。 |
| [`egs/`](egs)、[`tests/`](tests)、[`doc/`](doc)、[`docs/`](docs) | YAML/起動例、テスト、設計、利用・原理ガイド。 |

ワークスペースは**Python 3.12–3.14**とルートの固定依存関係を使用します。[環境導入](docs/usage/installation.md)後、リポジトリのルートで起動してください。

```text
.venv-secure/Scripts/python.exe -B egs/entrypoints/check_runtime.py --role web
.venv-secure/Scripts/python.exe -B start.py --host 127.0.0.1 --port 8000
```

`http://127.0.0.1:8000/app/`を開きます。Linuxでは環境を作成して`.venv-secure/bin/python`を使います。設定はegsのYAML、鍵はローカル.env/.llm_envに置きます。[アクセス・ソースレビュー規則](docs/usage/access_and_execution.md)も確認してください。Qlib信号分析とネイティブWorkflowは別々に設定・検証します。実取引は実際の接続先と確認が必要です。

### Installable Python package

The distribution is `b001-all-in-one`; the existing import namespace remains
`src`. Build wheel and source archives with `uv build`, then install the wheel
with pip or uv. Editable development remains supported:

```text
python -m pip install .
# Alternative: uv sync --locked
aiquant-server --workspace ./aiquant-workspace
```

Use `python -m src --workspace ./aiquant-workspace` for module startup;
`aiquant` provides the client CLI. Source/PyCharm users can still run `start.py`.
Select a workspace outside the installed package directory; `.env`, configuration,
data and logs belong there. Non-strict startup is the default; strict checks are
opt-in. Windows Python 3.12–3.14 is supported (tested patch versions are listed
in the guide); Linux installation CI is configured but was not executed locally.
Optional workers and external tools retain their own requirements.
See [package installation and workspace usage](docs/usage/python_package.md).

---

## 4. 📖 紹介

### 対象者

- 🏢 **機関投資家**
- 👨‍💻 **個人投資家（プログラミング基礎あり）**
- 🌱 **個人投資家（プログラミング基礎なし）**

### プロジェクト構成

```
ai_quant_trade
├── ai_notes ........... 金融クォンツトレーディング知識（Markdown / Jupyter Notebook 知識体系）
│   ├── 资源 ........... Web全体から継続的に収集された優れたリソース
│   ├── 实战 ........... 各種ツール、フレームワーク、ライブラリの使用と落とし穴の実録
│   └── 热点 ........... 金融市場のホットトピック、技術ホットトピック、論文解説
├── src ................ 統合ワークスペースとモジュール化Gradio
├── egs ................ YAML設定と起動例
├── tests .............. 単体・統合・ブラウザ検証
├── doc ................ 設計資料
├── docs ............... 利用・原理ガイドと文書サイト
├── start.py ........... ワークスペース起動
├── egs_aide ........... 補助トレーディングツール（板監視神器など）
├── egs_alpha .......... アルファライブラリ & アルファ発掘
├── egs_data ........... データ取得と処理（Wind / オープンソースツール）
├── egs_fin_nlp ........ テキスト分析（感情分析など）
├── egs_llm ............ 大規模モデル応用（株価予測 / 金融分析）
├── egs_online_platform  オンライン投研プラットフォーム戦略（JoinQuant / Uqer）
├── egs_trade .......... ローカル量化株取引戦略
│   ├── paper_trade .... 実取引シミュレーション（Wind）
│   ├── rl ............. 強化学習による株取引
│   ├── ms_qlib ........ Microsoft Qlibフレームワーク
│   └── vanilla ........ 伝統的なルールベース戦略
├── runtime ............ モデルデプロイと実使用
├── tools .............. 補助ツール
└── README.md
```

> 統合ワークスペースはルートのrequirements.txt/pyproject.tomlと任意のモデル依存を使用します。従来のegsサンプルは各プロジェクトの依存ファイルを使用し、全部を同じ環境へ混在させないでください。

---

## 5. 🌟 awesome_projects（重点推薦）

> 📁 **ディレクトリ**: [awesome_projects](awesome_projects/en/README.md)
> **対応言語:** [English](awesome_projects/en/README.md) · [简体中文](awesome_projects/zh/README.md)
>
> ⭐ **本リポジトリの精华セクション**：Web全体の膨大な資料から選別・整理・レビューした高品質な量化リソースをワンストップで取得！

### 🎯 これは何ですか？

これは本リポジトリの最もコアな「リソースの宝庫」です — **Web全体の数万件の資料から選別・整理・レビューに多大な労力を費やし**、クォンツトレーディングの全フローに従って分類し、必要なツールと資料を素早く見つけられるようにしています。

### ✨ 四大特色

- 🔍 **精鋭選出**：Web全体の膨大なリソースから精選、繰り返し落とし穴を踏むのを回避
- 📂 **明確な分類**：クォンツトレーディングの全フロー（データ→戦略→バックテスト→取引）に従って分類、ニーズに応じて検索しやすい
- 📝 **レビュー解説付き**：リンクの羅列だけでなく、優缺点分析と入門ガイド付き
- 🔄 **継続的更新**：技術の発展に追随し、新しいリソースを継続的に収録

### 📚 リソース分類一覧

| 番号 | カテゴリー | コアコンテンツ |
|:---:|:---|:---|
| 📚 [00-basics](awesome_projects/en/00-basics.md) | 入門学習 | 株式学習ガイド、入門チュートリアル |
| 🎓 [00-learning-resources](awesome_projects/en/00-learning-resources.md) | 学習リソース | GitHub量化リソース、オープンソースプロジェクト集約 |
| 📊 [01-data](awesome_projects/en/01-data.md) | データ取得 | データ取得ツール、ニュースデータ、マルチモーダルデータ |
| 🏗️ [02-comprehensive-frameworks](awesome_projects/en/02-comprehensive-frameworks.md) | 主要量化フレームワーク | Qlib、WonderTraderなど |
| 🔄 [03-backtesting-frameworks](awesome_projects/en/03-backtesting-frameworks.md) | バックテストツール | Backtrader、Zipline、RQAlphaなど |
| ⛏️ [04-factors](awesome_projects/en/04-factors.md) | アルファライブラリ | alphalens、ta_libなど |
| 💹 [05-trading-strategies](awesome_projects/en/05-trading-strategies.md) | 戦略リソース | 伝統/深層学習/強化学習/研報再現/ポートフォリオ |
| 🛠️ [06-assistant-tools](awesome_projects/en/06-assistant-tools.md) | 補助ツール | K線パターン認識、板監視、オフィスツール |
| 📊 [07-visualization](awesome_projects/en/07-visualization.md) | 可視化 | 量化チャートと可視化 |
| 🧠 [08-knowledge-graphs](awesome_projects/en/08-knowledge-graphs.md) | ナレッジグラフ | 従来型とLLM型ソリューション |
| ⚡ [09-high-frequency-trading](awesome_projects/en/09-high-frequency-trading.md) | 高頻度取引 | 暗号通貨高頻度取引 |
| 🤖 [10-llm](awesome_projects/en/10-llm.md) | LLM金融応用 | FinGPT、FinRobot、TradingAgents、Agent、RAGなど |
| 🌐 [11-research-platforms](awesome_projects/en/11-research-platforms.md) | 投研プラットフォーム | 無料量化プラットフォーム集約 |
| 💻 [12-trading-platforms](awesome_projects/en/12-trading-platforms.md) | 取引プラットフォーム | EasyTrader、VN.Pyなど |
| 📄 [13-research-reports](awesome_projects/en/13-research-reports.md) | 研報類 | 研報再現とソース |

### 🔥 重点推薦コンテンツ

- 🤖 **金融における大規模モデルの応用**：FinGPT、FinMem、Self-Reflective、Stock-chain、TradingAgents、FinRobotなどの最新研究と実践をカバー
- 🛠️ **Skillパック集（60+）**：纏論、技術分析、量化統計、ファンダメンタルズ分析、暗号通貨、マクロ分析などの専門Skillを含む
- 📊 **バックテストフレームワーク多次元比較**：Backtrader、Zipline、RQAlpha、PyAlgoTrade、QuantDiggerなどの多フレームワーク実測比較
- 🔬 **研報再現**：選り抜きの高品質な証券会社研報と再現コード付き
- 💹 **取引戦略フルセット**：伝統的なダブル移動平均から強化学習、グラフニューラルネットまで、各タイプの戦略リソースをカバー

> 💡 **使用建議**：[awesome_projects](awesome_projects/en/README.md)ディレクトリに入ってニーズに応じて閲覧してください；各プロジェクトには Stars、License、保守状況、ドキュメント/ホームページ、価値レビューを追記しています。

---

## 6. 🚀 クイック_START

新しい**srcワークスペース**は[環境導入](docs/usage/installation.md)と[利用ガイド](docs/usage/workspace.md)に従い、Python 3.12–3.14のプロジェクト環境でルートのstart.pyを起動します。

従来サンプルは対象egsディレクトリ内のrequirementsとREADMEに従ってください。Pythonや任意のライブラリの要件はサンプルごとに異なります。

---

## 7. 📊 ローカル量化戦略

> 📁 **コードディレクトリ**: [egs_trade](egs_trade)
>
> 🎯 各サンプルには原理、使用方法、コード解説まで揃った完全なチュートリアルが付いています。

ローカルで独立したクォンツトレーディングシステムを構築でき、以下の戦略タイプをカバーします：

| カテゴリー | 戦略 | 状態 |
|:---:|:---|:---:|
| 🤖 AI戦略 | 強化学習、グラフネットワーク、深層学習、機械学習、高頻度取引、アルファ発掘、大規模モデル | ✅ / 🔨 |
| 📐 伝統的戦略 | ルールベース戦略（ダブル移動平均、ポートフォリオ管理等） | ✅ |

### 🧠 強化学習戦略

> 📁 **コードディレクトリ**: `egs_trade/rl`

2017年のAlphaGoと柯潔の囲碁対決以来、深層強化学習が一大ブームになりました。

機械学習や深層学習と比較して、強化学習は**最終目標指向型**（インタラクションを目標とする）であり、他の多くの方法は孤立したサブ問題（「株価予測」「市場予測」「取引決定」など）を考慮し、インタラクティブなアクションを直接取得することができません。強化学習は「指揮者のタスクを完了する」ことに直接向き合い、一連のアクションシーケンスを取得できます。

**戦略リスト：**

| **番号** | **戦略** | **論文** |
|:---:|:---|:---|
| 1 | [プロトタイプ](egs_trade/rl/a001_proto_sb3) | — |
| 2 | [FinRLチュートリアル0-NeurIPS2018](egs_trade/rl/a002_finRL_tutorial/a01_Stock_NeurIPS2018) | [Practical Deep Reinforcement Learning Approach for Stock Trading](https://arxiv.org/abs/1811.07522) |

**バックテスト結果：**

| **番号** | **戦略** | **市場** | **年率収益** | **最大ドローダウン** | **シャープレシオ** |
|:---:|:---|:---|:---:|:---:|:---:|
| 1 | [プロトタイプ](egs_trade/rl/a001_proto_sb3) | 中国A株 | — | — | — |
| 2 | [FinRLチュートリアル0-NeurIPS2018](egs_trade/rl/a002_finRL_tutorial/a01_Stock_NeurIPS2018) | 米国ダウ30 | 53.1% | -10.4% | 2.17 |

### 📐 伝統的戦略

> 伝統的戦略は時代遅れに見えるかもしれませんが、操作性が高く、まだ一定の価値があります。深層学習や機械学習は、しばしばルールと組み合わせて使用する必要があります。

1. **[ダブル移動平均戦略 + シンプル手書きバックテストフレームワーク](egs_trade/vanilla/double_ma)**
   - [詳細使用チュートリアル](egs_trade/vanilla/double_ma/文档教程)
   - 戦略コード + 自作の手書きバックテストフレームワークを含む
   - 買いシグナルと売りシグナルを示す優れたプロットを含む
   - 🎯 目標：このサンプルを通じて、クォンツトレーディングの完全なフレームワーク構築方法を理解する

2. **[ポートフォリオ管理7節授業](egs_trade/vanilla/portfolio_optimization)**

---

## 8. 💰 実取引

> 📁 **コードディレクトリ**: [egs_trade](egs_trade)

### 実取引シミュレーション

1. **[Windローカル実取引シミュレーション：ダブル移動平均戦略](egs_trade/paper_trade/wind)**
   - Windソフトウェアを利用した実取引シミュレーション
   - Windは各大金融機関の第一選択肢のデータソースとなることが多く、価格が高いため、機関での使用により適しています
   - 🏢 使用対象：機関

---

## 9. 🛠️ 補助トレーディングツール

> 📁 **コードディレクトリ**: [egs_aide](egs_aide)

1. **[EXCELで板を見る V1](egs_aide/excel_stock_monitor/v1)**
   - 👀 板見時に発見されにくい
   - 📋 監視する銘柄をカスタマイズ可能
   - ⚡ Excelで素早く計算とデータ処理が可能

2. **["サボり株取引"神器 V2：モジュラー板監視システム](egs_aide/excel_stock_monitor/v2)** 🆕

   ![板監視神器V2・英語の機能紹介図](.README_images/workspace/en/legacy-monitor.gif)

   - 🏗️ **アーキテクチャリファクタ**：単一ファイルからモジュラー`excel_monitor`パッケージにアップグレード、Sheet Handlerパターン、各Sheetのリフレッシュが互いに分離
   - 🔔 **警報モニタリング**：カスタマイズ可能な騰落率/価格上限・下限、トリガーで行全体が赤く変わる + ポップアップ通知
   - 📈 **K線チャート**：ExcelでボタンをクリックするだけでK線チャートを描画（mplfinanceローソク足 + 移動平均線）、ソフトウェアを切り替える必要なし
   - 💰 **資金感情**：新Sheetが北向資金 + Weibo世論 + ニュース感情 + 株吧ホットを集約
   - 🔍 **銘柄プール選別**：全A株内蔵、コード/名前/拼音頭文字のあいまい検索 + ドロップダウンで直接選択、コードを調べる必要なし
   - 🔄 **マルチソースフォールバック**：qstockメインソース + akshare/東財/腾讯/網易/efinanceバックアップ、単一障害時に自動切替
   - ⚙️ **ホット設定リロード**：YAML + Excel「設定」Sheet、選択銘柄/リフレッシュ間隔をExcelで変更してホット適用、再起動不要
   - 🧪 **すぐ使える**：ワンコマンドでExcelテンプレート（7 Sheet）を自動生成、事前に銘柄リストの準備不要
   - ✅ **ユニットテスト**：pytestでコアロジック（156項目）をカバー、長時間安定稼働可能

3. **[Streamlitリアルタイム相場モニタリング](egs_tools/a02_market_monitor_via_streamlit)**
   - 🌐 Webベースのリアルタイム相場ダッシュボード

---

## 10. ⛏️ アルファ発掘

> 📁 **コードディレクトリ**: [egs_alpha](egs_alpha)

### アルファ発掘戦略

| **番号** | **戦略** | **論文** |
|:---:|:---|:---|
| 1 | [機械学習による5000アルファ自動発掘と株価トレンド予測](egs_alpha/auto_alpha/tsfresh) | — |

### アルファライブラリ

| **番号** | **アルファライブラリ** |
|:---:|:---|
| 1 | [alpha101](egs_alpha/alpha_libs/alpha101) |
| 2 | [stockstats](egs_alpha/alpha_libs/stockstats) |
| 3 | [ta_lib](egs_alpha/alpha_libs/ta_lib) |

---

## 11. 💾 データ処理

> 📁 **コードディレクトリ**: [egs_data](egs_data)

- 各種一般的なデータソースの使用詳細
- 統一されたデータソースインターフェース

![データソース図](.README_images/数据源.png)

---

## 12. 📝 テキスト分析

> 📁 **コードディレクトリ**: [egs_fin_nlp](egs_fin_nlp)

| **番号** | **ツール** |
|:---:|:---|
| 1 | [**StructBERT市場感情分析**](egs_fin_nlp/emotion_analysis/01_StructBert_Binary_Class) |

---

## 13. 🤖 大規模モデル応用

> 📁 **コードディレクトリ**: [egs_llm](egs_llm)

| **番号** | **ツール** |
|:---:|:---|
| 1 | [**大規模モデル金融市場分析（動画チュートリアルはプラネットまたはWeChatアカウントにて）**](egs_llm/b01_app/a01_hot_topic_report/v1_proto_internet) |
| 2 | [**Unsloth推論型株価予測モデル訓練（オープンソースコード、詳細ガイド+モデルはプラネットにて）**](egs_llm/a01_train/a01_unsloth_stock_forcaster) |

---

## 14. 📚 プログラミングおよびAI基礎知識

メンテナンスを容易にするため、従来の`ai_wiki`ディレクトリの内容（システム操作、プログラミング基礎、AI基礎、AI実践など）は、リポジトリ**AI大規模モデル落とし穴ガイド**に独立して同期されています。

実際開発で遭遇した大量の問題と解決策が記録されており、最先端技術の発展をリアルタイムで追跡しています。ぜひフォローとStar ⭐をお願いします

> ✨ **AI大規模モデル落とし穴ガイド**
> - **Github**: https://github.com/charliedream1/ai_wiki
> - **Gitee（国内ミラー）**: https://gitee.com/charlie1/ai_wiki.git
> - **紹介**：各種実用的な事例を共有し、最先端技術の発展を追跡。AIフルスタックの知識を網羅 — 大規模モデル、プログラミング技術、機械学習、深層学習、強化学習、グラフニューラルネット、音声認識、NLP、画像認識などの分野をカバー

---

## 15. 🌐 オンライン投研プラットフォーム

> 📁 **コードディレクトリ**: [egs_online_platform](egs_online_platform)

国内の量化プラットフォームとしてはJoinQuant、Uqer、MiRuo、GuoRen、BigQuantなどがあり、興味のある読者は自由に試すことができます。

投研プラットフォームは、量化愛好家（クォント）のためにカスタマイズされたクラウドプラットフォームで、無料の株価データ取得、正確なバックテスト、高速実取引インターフェース、使いやすいAPIドキュメント、易から難への戦略ライブラリを提供し、戦略の迅速な実装と検証を容易にします。

> ⚠️ **注意**：以下の戦略は記述されたバックテスト期間でのみ有効であり、詳細なチューニングや全期間検証を行っていません。全期間有効を保証できる戦略はなく、実運用で使用する場合は慎重にお願いします。

### JoinQuantプラットフォーム

> 🔗 [JoinQuantプラットフォーム](https://www.joinquant.com/) · ぜひフォローしてください：**量客攻城狮**
>
> - 具体的な戦略の詳細紹介とソースコードについては、対応する戦略リンクをクリックして確認してください
> - JoinQuant使用紹介：[egs_online_platform/聚宽_JoinQuant](https://github.com/charliedream1/ai_quant_trade/tree/master/egs_online_platform/%E8%81%9A%E5%AE%BD_JoinQuant)
> - この部分のコードは[**JoinQuantプラットフォーム**](https://www.joinquant.com/)でのみ実行可能です

**株式量化戦略：**

| 戦略 | 収益 | 最大ドローダウン |
|:---|:---:|:---:|
| [**機械学習-動的因子選択戦略**](https://www.joinquant.com/view/community/detail/f2a9d2ec6d4ad18882fa0a364fb9123d) | 12.3% | 38.93% |
| [**小型株+複数移動平均量化株取引**](https://www.joinquant.com/view/community/detail/c754d315a391f39f61858dfe3275f45f) | 58.4% | 46.61% |
| [**龍虎榜-長を見て短を行う**](https://www.joinquant.com/view/community/detail/0986c3b92578952cc22c52f0a5ea4664) | 41.82% | 26.89% |
| [**强势株+トレンドライン判断+損切り利確**](https://www.joinquant.com/view/community/detail/c0390ceabdc1b3365df343490b7caf28) | 10.09% | 21.449% |

**株式分析研究：**

- [ハンズオン「機械学習-動的マルチ因子選股」（保姆級チュートリアル付き）](https://www.joinquant.com/view/community/detail/4fa769264b0bf6489b36351b43e37012)
- [龍虎榜データスクリーニングとフィルタリング](https://www.joinquant.com/view/community/detail/a3a95cc7e53092aaea510d93bab9cb96)
- [コンセプトセクターのデータ取得と選別](https://www.joinquant.com/view/community/detail/d1bf674ad163654aa263dac859762c90)
- [詳細：株価データ取得とグラフィカル分析（詳細コード付き）](https://www.joinquant.com/view/community/detail/8fe84d0d25dcf1a6da72e442460cdf36)

---

## 16. 📖 量化リソースコレクション

> [(Zhihuで2.6万回読まれた記事) 史上最全AI株式量化取引ツールとオープンソースプロジェクト集約](https://zhuanlan.zhihu.com/p/562878605)

すべてのツールを再分類しレビューして、[ai_notes](ai_notes)フォルダに収録し、検索しやすくしています。

🎯 **開発中：**
- すべてのツールのレビューを継続的に行い、選択を容易にする
- 各ツールの優缺点を継続的に記録し、比較表を形成、選定を容易にする
- 使用方法を継続的に記録：大で全的なチュートリアルは行わず、最も一般的で実用的な機能のみを列挙して迅速な入門を可能にする

---

## 17. 🎁 付属リソース

本コードリポジトリは**有料と無料の並行**原則を遵守しています。

### 💎 有料リソース — ナレッジプラネット

> ナレッジプラネット公式サイトで登録すると、ユーザー権益が保証されます。[プラネットコンテンツ紹介](docs/community)

<font face="逐浪立楷" color=#00bfff>
🔥 1日0.1元から | 独占速成コース | 無痛学習 | 📺動画チュートリアル | 質疑応答 |
オープンソース落とし穴ガイド | 自作ツールコード | 3分動画論文速読 | 図書館 |
Web最安値の量化プラネットの一つ | 3日以内不满意無料返金
</font>

👇 以下のQRコードをスキャンまたはリンクをクリックして、プラネットに入ってより詳細な紹介を確認 🎏

**プラネット動画紹介：**
- プラネット使用ガイド：https://mp.weixin.qq.com/s/SGc49e0xf24q5aUbf3rO0g?token=2028063978&lang=zh_CN
- 学習ルートおよびグループ内リソース使用：https://mp.weixin.qq.com/s/3-U048mc0riVsdETrKr77g

**プラネット参加リンク：**
- [AI智投星球](https://t.zsxq.com/dHt9l)：AI量化取引速成、最先端技術、実戦ケース、リソースライブラリ
- [AI速成营](https://t.zsxq.com/q42Js)：プログラミング、大規模モデル、AI基礎、原理、金融方向の実戦と就職などの速成とケース共有を深く補足、AI智投星球と相互補完

**プラネット紹介：**
- [**プラネットコンテンツ紹介**](docs/community/01_星球介绍.md)
- [**新規ユーザー使用ガイド**](docs/community/02_新人使用指南.md)

👇 QRコードをスキャンして「プラネット」のより詳細な紹介を確認してください（面白い漫画があります）！

<div align="center">
<img src=".README_images/知识星球_量化海报.png" width=245 height="520" alt="ナレッジプラネット-量化"/>
<img src=".README_images/知识星球_大模型海报.png" width=245 height="620" alt="ナレッジプラネット-大規模モデル"/>
</div>

> 🎯 本コードリポジトリは継続的に更新されますが、一部のコードはプライベート保守となりプラネットでのみ閲覧可能です。対応する機能はリポジトリで注記されます。

---


### 🆓 無料リソース

**WeChat公式アカウント**

🔥 最新ニュースをリアルタイムでフォロー
🎁 <font color=orange>任意の記事をフォロー＆いいねして、管理者にDMを送ると、精美な量化資料パックを無料プレゼント！</font>

<img src=".README_images/公众号链接.png" width="320" height="120" alt="WeChat公式アカウント" align=center />

---

- [Zhihu：576フォロワー](https://www.zhihu.com/people/yi-dui-ji-mu-zai-kuang-xiang)
- [JoinQuant：599フォロワー](https://www.joinquant.com/user/d7aafd0b8b767b735bfb6f3639c81a6c)

---

**コードリポジトリ（永久無料）**

> ✨ **AIクォンツトレーディングボット**
> - **Github**: https://github.com/charliedream1/ai_quant_trade
> - **Gitee（国内ミラー）**: https://gitee.com/charlie1/ai_quant_trade.git

**本リポジトリの付属プロジェクト**

> ✨ **AI驯龙笔记（AIドラゴン調教ノート）**
> - **Github**: https://github.com/charliedream1/ai_wiki
> - **Gitee（国内ミラー）**: https://gitee.com/charlie1/ai_wiki.git
> - **紹介**：各種実用的な事例を共有し、最先端技術の発展を追跡。AIフルスタックの知識を網羅 — 大規模モデル、プログラミング技術、機械学習、深層学習、強化学習、グラフニューラルネット、音声認識、NLP、画像認識などの分野をカバー

---

## 18. 💖 ご支援のお願い

ご支援は私の前進の原動力です。「0.1元」でも大変嬉しいです。ご支援ありがとうございます \(^o^)/

<div align="center">
<img src=".README_images/支付宝收款码_alma_new.jpg" width="300" height="390" alt="AlipayQRコード"/>
&nbsp;&nbsp;&nbsp;&nbsp;
<img src=".README_images/微信收款码_alma_new.jpg" width="300" height="390" alt="WeChatQRコード"/>
</div>

---

## 19. 💬 ディスカッション

[Github Discussions](https://github.com/charliedream1/ai_quant_trade/discussions)でディスカッションを開始することを歓迎します。

## 20. 🐛 テクニカルサポート

- [Github Issues](https://github.com/charliedream1/ai_quant_trade/issues)に問題を提出することを歓迎します
- ナレッジプラネットに参加して、より多くのテクニカルサポートを取得
  - [AI智投星球](https://t.zsxq.com/dHt9l)：AI量化取引のナレッジ共有に焦点
  - [大規模モデル落とし穴ガイド](https://t.zsxq.com/q42Js)：プログラミング、大規模モデル、AI応用エンパワーメントに焦点

## 21. ❓ よくある質問

ドキュメントをご覧ください → [**よくある質問**](docs/faq)

## 22. 📄 引用

```bibtex
@misc{ai_quant_trade,
  author={Yi Li},
  title={ai_quant_trade},
  year={2022},
  publisher = {GitHub},
  journal = {GitHub repository},
  howpublished = {\url{https://github.com/charliedream1/ai_quant_trade}},
}
```

---

<div align="center">

**もしこのプロジェクトがお役に立ちましたら、Star ⭐ でサポートしてください！**

[![Stargazers over time](https://api.star-history.com/svg?repos=charliedream1/ai_quant_trade&type=Date)](https://star-history.com/#charliedream1/ai_quant_trade&Date)

</div>
