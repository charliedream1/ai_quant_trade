# Market Rankings and Embedded Analysis Reports

Approved. Last updated 2026-12-04 (UTC+08:00).

## Market rankings

Add a stock rankings section under **Market Analysis → Quotes and Sectors**. Keep the index chart above it. Use one table with a compact ranking selector and a shared scope filter. The scope starts with the selected market and can be narrowed by industry or concept board wherever the provider supplies constituent coverage. Reuse the existing sector and constituent sources. Rank after applying the scope and surface the observed market, number of eligible securities, as-of time, source, and any partial coverage. Load the table independently of the index and sector sections. Allow opening the selected security in Stock Analysis.

| Ranking | Definition and availability |
| --- | --- |
| Gainers and decliners | Separate ascending and descending rankings by percentage change from the applicable prior close. |
| Turnover value | Rank by traded value in the instrument's local currency. |
| Turnover rate | Rank by traded shares relative to the provider's stated outstanding-share basis. |
| Intraday range | Rank by high minus low expressed as a percentage of prior close when all inputs are available. |
| Volume ratio | Rank only where the provider supplies a comparable relative-volume field with a documented basis. |
| Limit-up and limit-down | Offer an A-share view where product and date-specific price limits can be verified. |
| Exchange trading disclosures | Show the A-share post-close disclosure list, date, inclusion reason and available buy and sell amounts, with a link to the original disclosure. Support filters by exchange, industry and concept when classifications are available. |

Use the most recent published trading date as the initial disclosure date and show the actual date returned. Separate data availability, no rows matching filters and failed refreshes in the UI. Verify supported row coverage by market before enabling additional ranking types. [Shanghai Stock Exchange trading disclosures](https://www.sse.com.cn/disclosure/diclosure/public/inquirydata/index.shtml) · [Shenzhen Stock Exchange trading disclosures](https://www.szse.cn/disclosure/deal/public/index.html)

## Indicator descriptions and risk text

The macro page currently keeps its definitions in a separate group of expandable controls under the table. Add a visible short description in each table row for all eight configured indicators. Display label, observation period, unit, measurement basis and change from the previous comparable period. Keep an adjacent tap and keyboard-accessible detail action for definition, what a rise or fall means and original methodology. Preserve the table's color scales with direction in text. Include the PMI threshold of 50 and explain that a rising growth rate and a rising absolute level are different readings. Use the existing bilingual indicator guide as the source of copy. Show definitions with the initial layout so a source failure leaves them readable. [National Bureau of Statistics indicator guide](https://www.stats.gov.cn/zs/tjws/tjzb/202301/t20230101_1903797.html)

Use a small shared risk footer at the end of every platform content view, including embedded views and report previews. Reuse the outer module footer where it is visible and keep one footer in the active content flow. Use bilingual copy. An example for the Chinese interface is “风险提示：市场有风险。行情、回测和 AI 分析仅供研究参考，历史表现不代表未来结果。” Apply the same meaning to saved HTML reports.

## Embedded market analysis

Open **Analyze with AI** as an embedded view within Market Analysis. Keep the application shell, selected market and source tab context. Show the CLI and report controls at the top, then progress, saved reports and HTML preview. Reuse the authenticated analysis API and its scoped job, artifact, cancellation and history behavior. On leaving the view, release the status subscription. When it opens again, resume from the selected job ID. Page entry loads settings and catalogue metadata. A model run starts only when the user selects a report preset. Keep keyboard operation and browser back navigation in the acceptance tests.

## CLI capabilities and usage

The embedded page currently accepts Codex and WorkBuddy. Codex already has a model-specific reasoning selector and isolated workspace modes. The WorkBuddy desktop-backed adapter is explicitly text-only and only advertises read-only behavior and backend-default reasoning. The installed TRAE CLI reports version 0.120.42. Its noninteractive help advertises a permission mode, while the current app adapter pins plan mode and defines no reasoning flag. TRAE 2.0 documentation describes reasoning and quota in its interactive status line. Review and verify the exact noninteractive protocol per version before mapping any more choices into the web UI. Use the same capability rules at selection and submission, and display the effective mode and a clear explanation for fixed fields. Keep report generation confined to evidence and its authorized workspace. [TRAE CLI usage](https://docs.trae.cn/cli_basic-usage) · [WorkBuddy CLI permissions](https://www.workbuddy.cn/docs/cli/permissions) · [WorkBuddy CLI commands](https://www.workbuddy.cn/docs/cli/slash-commands)

Show the provider-reported model rate before a run. Persist sanitized per-run usage data and display actual tokens, points or monetary cost only with its reported unit. Aggregate multiple calls only when the units match. A token count, model multiplier and reported USD value are distinct from an account point deduction. Preserve the free WorkBuddy default where the catalogue confirms it. If an authorized official mechanism exposes the account's current point balance and used points, display those numbers with refresh time and provider attribution. The current adapter supplies token counters and a reported USD cost. Official WorkBuddy documentation locates point balances and deductions in the account center. Official TRAE documentation describes subscription accounting and interactive quota visibility. Programmatic account balances for the installed profiles remain unverified. Provide links to account usage pages for unavailable figures. [WorkBuddy plans and usage](https://www.codebuddy.cn/docs/workbuddy/Usage) · [TRAE plans and billing](https://docs.trae.cn/ide_plans-and-billing)

## Report evidence and rendering

The inspected Chinese **Market and Macro** artifact decoded as UTF-8. Chromium rendered the same paragraph text and one chart in the downloaded file and sandbox preview. The saved macro evidence included only one observation each for the one-year and over-five-year LPR series. The evidence collector supplied a current index snapshot and date-filtered macro observations. The chart builder has handlers for indices, sectors, and price history, with no macro-series handler. This accounts for the limited chart set and sparse macro discussion in the inspected report. The exact garbled text reported by the user was not reproduced in this sample.

Collect dated index history for the selected range and explicit macro observations with period, unit, publication date where known, and revision status. Include a clearly labeled previous comparable observation for explaining a change when it falls outside the range. Preserve captured point-in-time constraints for historical requests. Build numeric charts and tables deterministically from observations. Feed compact validated figures and source IDs into the existing text model workflow for interpretation.

| Report | Evidence and planned visual |
| --- | --- |
| Market and macro | Indexed benchmark trends over comparable dates. Macro trend panels use compatible units and show the latest value and comparison in a table for series with only one observation. |
| Sectors and themes | Directional sector returns and available breadth. Connect each material theme to dated source evidence. |
| News and policy | An event timeline and category counts where a representative corpus was collected. A dated list with original links for a small corpus. |
| Research report digest | Dated evidence matrix showing publisher coverage, thesis, and disagreements. Mark summaries and metadata when source full text is unavailable. |
| Fundamentals and financials | Financial trends grouped by comparable periods, units and accounting basis, with earnings, margins and cash flow where available. |
| Technicals and risk | Chronological price and volume series with supported technical measurements. |
| News and disclosures | Verified issuer news and disclosure timeline with original links. |

Render the report as a concise executive summary, evidence visualizations and structured narrative. Keep raw evidence in an expandable appendix. Validate source IDs, chronology, chart point counts and required content sections. When an expected source is unavailable, display its coverage gap in the relevant section. Verify the same UTF-8 artifacts in preview, download, and offline opening with Chinese headlines, escaped text and representative CJK fonts. Capture the browser console and compare visible text to the stored report body. Apply the acceptance matrix to all seven presets.
