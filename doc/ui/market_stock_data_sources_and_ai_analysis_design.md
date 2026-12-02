# Market and Stock Data Sources and AI Analysis

Approved and implemented. 2026-12-02 (UTC+08:00).

## Data source footers

Place a compact, readable source footer at the bottom of each Market Analysis and Stock Analysis tab with data. Roll out the same component to the Overview, watchlist and screening results, and research report and paper lists where the currently displayed results carry provider metadata.

Derive the footer from the completed response for that tab, market, and security. Group sources by dataset when an active view combines quotes, order book, history, company profiles, disclosures, and headlines. Show the provider that supplied the displayed rows, the observation or publication time when available, and whether the result is delayed, cached, simulated, partial, or unavailable. Distinguish source time from fetch time. If a data adapter supplies only a configured service name, label it as such until actual origin is recorded. Link to public provenance and escape provider-supplied text. The footer reuses the existing data results, avoids a separate network request, and resets with its result when the user changes scope.

## Macroeconomic indicator guide

Keep the numeric table compact. Place a row of labelled indicator controls below the table. Pointer hover shows a short description. Click, tap, or use the keyboard to expand the definition, period and basis, the usual reading of an increase or decrease, and the official methodology link. Provide the guide in Chinese and English from project configuration so help remains available when a source is down. Preserve the table's color scale.

| Series | Interpretation to expose |
| --- | --- |
| Cumulative GDP year over year | Growth in cumulative output against the same period last year. A rise means faster year-over-year growth. A fall means slower growth, which can still be positive. |
| CPI year over year | Consumer price change against the same month last year. A rising rate means faster consumer price growth or a smaller decline. A falling rate means slower growth or a larger decline. |
| PPI year over year | Industrial producer selling price change. A rise indicates firmer factory-gate prices compared with a year earlier. A fall indicates weaker pricing. Industry mix and input costs affect the interpretation. |
| Manufacturing PMI | Monthly survey diffusion index. Read the change and the level around 50 together. Below 50 with an increase indicates a slower rate of contraction. Above 50 with a decrease indicates a slower rate of expansion. |
| M2 year over year | Growth of broad money against a year earlier. A higher or lower growth rate indicates faster or slower money supply growth. Read alongside credit and activity measures. |
| Aggregate financing flow | Financing obtained by the real economy during the period. Compare like periods and account for seasonal issuance and lending patterns. |
| One-year and over-five-year LPR | Loan pricing benchmarks for the stated tenors. Rising or falling quotes generally change benchmark borrowing costs in the same direction. The spread and contract reset period affect actual borrower rates. |

Use the [National Bureau of Statistics guide to major economic indicators](https://www.stats.gov.cn/zs/tjws/tjzb/202301/t20230101_1903797.html), the [GDP interpretation guide](https://www.stats.gov.cn/zs/tjws/zytjzbqs/gnsczz/202502/t20250226_1958799.html), the [manufacturing PMI methodology notes](https://www.stats.gov.cn/zwfwck/sjfb/202609/t20260930_1965449.html), and the [People's Bank of China monetary policy report](https://www.pbc.gov.cn/zhengcehuobisi/125207/125227/125957/5347949/afbfa5df25ee45889d916a2819b60a43/2024110815410752868.pdf#page=12).

## Market news

Replace the overlapping primary category and geography selectors with a visible category bar for All, Domestic, International, Company, Cross-border, and Unclassified. Retain finance, policy, and other existing news filters as secondary controls. Treat geography, subject, and company links as separate article attributes. A report on a domestic company's cross-border expansion can appear under both Company and Cross-border and only once in All. In a grouped view, use a stable display order and one primary section per article. Keep summaries, original links, publication times, provider and importance sorting visible.

On the live sample, Eastmoney returned 100 items with 73 symbol-tagged items. Sina 7x24 returned 50 items with 39 symbol-tagged items. Both adapters can supply company evidence. They do not supply a common authoritative geography field. The existing rule classified 58 Eastmoney and 27 Sina items as geographically unknown in that sample. Keep legitimate unknown cases visible and avoid deriving event geography from the publisher's location.

Use upstream symbol links, explicit provider taxonomy where documented, issuer disclosure metadata, and exact security or issuer matches first. Apply shared geographic and topic rules to the remaining titles and summaries. Keep existing market-relevance and deduplication logic. Version any classification metadata changes so cached news is reclassified and its existing records remain usable. Apply constraints before pagination and use the same filtered corpus for keyword analysis. Classification runs without a model. Source availability is shown for each market.

## AI analysis pages

Use dedicated, authenticated Market AI Analysis and Stock AI Analysis routes under one shared page implementation. The existing **Analyze with AI** buttons open a full page in a new browser tab and leave the research page available. Pass market, originating view, and validated stock selection through the application's scoped navigation. Keep large datasets, local paths, and credentials out of URLs. Resolve evidence server-side and retain ownership checks for runs, history, and downloads.

Put CLI, model, reasoning effort, permissions, start and end dates, and output directory at the top. Default the CLI to Codex. Reuse the shared daily model cache, cost labels and manual refresh. Ignore late catalog responses after a provider switch. Present supported reasoning efforts for the selected model and actual permission modes for the CLI. Default to read-only. For providers that support workspace write, limit that mode to the isolated job directory. Validate selections again at submission and show which parameters were applied. Opening the page, changing controls, and returning to a saved report do not generate new model responses.

The current resolver only checks the configured executable and the server process PATH. In the current terminal and project Python environment, Codex resolves and reports a version. The environment used for the reported failure is unverified. The report UI currently submits an empty reasoning effort and its Codex commentary runner fixes access to read-only. Improve executable detection for an explicit `.env` override, the server PATH, and Windows Desktop installs from verified installation locations. Share discovery across version checks, catalog and execution. Distinguish missing executable, failed version or launch, authentication problems, and model discovery errors. Leave model selection independent of installation discovery when valid cached metadata is available. Perform a run only when the chosen provider and capability are available.

Use the existing evidence, progress, cancellation, report rendering and history services. Both pages should show real stages for collecting evidence, preparing the Skill prompt, running the CLI, and validating and saving the report. Keep HTML preview, download, and report links to evidence. Bind configuration to the saved run so later input changes cannot change its scope. Support explicit cancellation and stop the owned child process tree and release the job slot. Existing strict historical experiment requirements still apply to experiment routes.

### Report buttons

| Page | Button | Skill and evidence |
| --- | --- | --- |
| Market | Market and macro review | Use the supplied `market_review` structure with the local economic analysis guide for indices, breadth, funding and dated macro releases. |
| Market | Sectors and themes | Adapt the industry workflow in `financial_research_reports` and reuse the local theme guide for sector trends, supported catalysts, and related companies. |
| Market | News and policy | Use the collection and verification stages from `market_review` for a dated, grouped review of material news and policy events. |
| Market | Research report digest | Use the evidence and report structure from `financial_research_reports` with dated research documents and links. |
| Stock | Fundamentals and financials | Use `company_analysis` for the selected issuer's business, financial statements, valuation context, and material gaps. |
| Stock | Technicals and risk | Use `company_analysis` and the project's stock technical references for price and volume, indicators, relative strength, and risk observations. |
| Stock | News and disclosures | Use the issuer and news-evidence stages of `company_analysis` for announcements, reported changes, event chronology, and source links. |

Turn the reviewed local Skill methods into versioned, packaged resources and fixed prompt templates. Record provenance and reuse terms. Keep runtime independent of the sibling checkout path. Adapt only the applicable research instructions and references, and use the existing job service for execution. Inject the validated market, symbol when applicable, inclusive start and end dates, market time zone, response language, and source evidence into the template. For date ranges beyond source coverage show coverage gaps. Distinguish date-filtered evidence, current snapshots, and revised data with unknown publication history. Check source observations before citing them as contemporaneous.

### Storage

Treat the selected directory as server-side storage. Resolve an administrator-configured output root first. For automatic Windows selection, enumerate local fixed data volumes in descending drive-letter order and choose the first writable volume with sufficient space. Exclude the system drive and recovery or reserved volumes. The current machine has a recovery partition after the data drive, so this policy selects E when writable. On Linux, use a configured root or an eligible writable data mount. Surface configuration guidance if no eligible destination exists. Keep paths configurable and out of version control.

Use a job-specific working directory and apply the chosen scratch root to child process temporary paths and intermediates. Store completed immutable HTML artifacts in the selected report root and retain ownership and artifact identity in history. Resolve destinations under approved roots and validate free space, permissions, path containment and cross-platform behavior. Keep per-job paths out of prompts and public diagnostics unless required for an authorized in-session action.

## Acceptance

- Verify both language modes and supported market switches with real data, provider fallback, timestamps, stale and unavailable states, and source footers on the correct tab. Record the active source independently of the configured default.
- Check keyboard, pointer and touch access to explanations for every configured macro series. Verify the PMI threshold, differences between levels and growth rates, and flow seasonality against the methodology.
- Use live Eastmoney and Sina samples and fixed edge cases to exercise news classification, overlap, missing metadata, unknown geography, pagination, sorting and filtered keyword results.
- Exercise the actual server-side Codex discovery under terminal and IDE-like PATHs, cached model selection, provider switching, reasoning effort, sandbox mode, and actionable diagnostics. Verify execution arguments without exposing account information. Exercise WorkBuddy and other available providers according to their capabilities.
- Open both new pages from their normal entry points. Verify button-to-Skill mapping, request dates and evidence coverage, progress, cancellation, HTML preview and download, history, and cross-window ownership. Test a real CLI with a small market request and a small stock request. Check Windows drive selection, Linux path handling, and absence of job output on the Windows system drive.
- Update the Chinese and English usage guides and the weekly changelog after implementation. Run the targeted unit and integration tests, browser checks, Ruff, mypy, adapted privacy and dependency checks, and the documentation builds. Stop services started for acceptance.
