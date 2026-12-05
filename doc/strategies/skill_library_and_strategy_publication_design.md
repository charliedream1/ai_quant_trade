# Skill Library and Strategy Publication

## Skill library

The repository contains 16 project Skill sources, including the strategy authoring prompt, 74 third-party example Skills, and 30 generated entries for CLI discovery. The project library is the canonical source. Example packs retain their resource files and upstream provenance. CLI exports retain the host-specific directory layout and already published Skill identifiers.

| Location | Contents |
| --- | --- |
| `src/skills/market/` | Market review, economic analysis, and their research workflow instructions |
| `src/skills/company/` | Single-stock analysis, relationship graphs, and stock debate |
| `src/skills/strategy/` | Strategy authoring, strategy composition, and the trading research contest |
| `src/skills/review/` | Backtest and ETF review |
| `src/skills/research/` | Alpha mining, theme refinement, and regime research |
| `src/skills/reporting/` | Shared report instructions and page-specific references |
| `egs/examples/skills/` | Broker research example and the Vibe-Trading collection grouped by its declared categories, with collection provenance and archived material |
| `.agents/skills/`, `.qoder/skills/`, `.codebuddy/skills/` | Project-local discovery copies generated from the canonical sources |

Use named Skill folders with a `SKILL.md` entry point. Keep method references, prompts, assets, and scripts with the Skill that uses them. Group the shared market and company analysis guides with their reporting Skill and retain the existing resource allowlist. Update CLI export lookup, report prompt loading, strategy authoring configuration, provenance, distribution inventory, CI paths, and bilingual documentation in the same migration. Keep recorded runs readable through their current Skill identifiers and archived references.

Move the example collection as intact resources. Classify the Vibe-Trading folders using their declared strategy, analysis, asset class, cryptocurrency, data source, flow, risk, and tooling categories. Check collection links and executable examples from the new locations. The installed user-level Skill libraries sit outside the repository migration.

## Strategy authoring contract

The authoring Skill receives the platform's current graph component catalogue and Python execution contract. The main instructions cover requirements, explicit assumptions, and format selection. Format-specific references cover valid graph combinations, normalized market and universe inputs, available bar fields, lifecycle methods, parameter schema, and signal fields. The result includes a strategy name, market, universe, configuration, and either the graph definition or Python source. The application retains the generated artifact and its provenance with the authoring job. Earlier jobs can use the same flow after the required metadata is supplied and the artifact is revalidated.

For graphs, reuse compilation and version publication. The panel shows the resolved plan and compatible market, with actions to open the editable graph or publish the reviewed draft to the strategy library. Publication returns the stored version and its registered strategy ID. The backtest form opens with that identity, the generated market and universe, and the existing date, benchmark, cost, and pool controls.

For Python, reuse source validation and strategy registration. The preview shows the expected entry point, parameter schema, and source checksum. The user can register the artifact directly into the library and record the existing checksum-bound source review from the same flow. A runtime contract check uses the existing bounded worker and normalized input bars after that review. Use the resulting strategy ID to open the standard backtest workflow. The review stays tied to the specific source bytes, including when a strategy is revised.

Run publication only when the user selects it. Repeated publication of the same job and unchanged artifact returns the existing entry. Backtest submission remains a separate action using reviewed settings. Both publication routes use the platform's normal library, historical run records, and results.

## Acceptance

- Verify discovery, report and workspace guide loading, local CLI exports, referenced files, distribution inventory, and MkDocs builds after the migration. Confirm that existing saved reports and authoring jobs still open.
- Use WorkBuddy to author a graph and a Python strategy with observable entry and exit conditions. Exercise preview, publication, library lookup, backtest submission, and result inspection through the browser. Check dates, order directions and quantities, and the version identified in the result using a small controlled replay.
- Check invalid graph or source output, cancelled jobs, repeated publication, and a source change after review. Verify that the UI identifies the exact step that needs correction.
