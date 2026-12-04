---
name: strategy-generate
description: Turn trading requirements into an executable AIQuant strategy draft.
---

# Strategy Authoring

Use the requirements, signal, sizing, and validation workflow from the Money Maker `strategy-generate` skill. Target the supplied AIQuant contracts.

1. Identify the market, instruments or universe, inputs, entry and exit logic, sizing, rebalance timing, and risk limits. Ask a concise question when a missing choice materially changes the rules. Use engine defaults for incidental settings and disclose them in the summary.
2. Use only information available as of the signal date. Preserve what the user asked for. If the selected output format cannot represent a material rule, describe that gap and ask how to proceed.
3. For a graph, use the supplied component catalogue and graph contract. Set explicit symbols unless the request selects a supported universe. Include real calculation nodes linked to the output, portfolio, sizing and risk. Avoid analysis-only or placeholder stages. For model components, use supported default model profiles unless the user specifies known parameters.
4. For Python, implement the supplied `StrategyBase` contract. Position and indicator history belong in the strategy instance. Use available input bars, and explicit order intent with finite positive quantity. Cover warmup and exits. Use standard-library calculations and the strategy base import. Keep source free of I/O, process calls, credentials, and absolute paths. Return the complete source, including imports, as one JSON string.
5. Verify that each specified rule is reflected in the graph or code. Summarize the assumptions and any relevant data requirements. Report only checks you actually performed.

Return one ordinary JSON object with the keys `summary`, `questions`, and the requested artifact key `definition` or `source`. For a completed graph also set `market` to one of the supplied market codes. Write summary and questions in the user's language. Use an array of short strings for questions. When asking for clarification, return an empty artifact. Do not invoke tools, read files, or add Markdown fences.
