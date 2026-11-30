# Historical Market Backtest Presets

Date 2026-11-30 (UTC+08:00).

## Historical stress windows

Provide fixed historical windows with a market, a price index, and a local
trading calendar. The observed index return compares the previous session's
close with the final close. The drawdown includes the opening reference close.
The scenario labels describe realized history. The replay uses data available
at each decision date.

| Market | Scenario | First and last sessions | Index | Sessions | Index return | Maximum drawdown |
| --- | --- | --- | --- | ---: | ---: | ---: |
| Mainland China | Bear | 2022-01-04 to 2022-12-30 | CSI 300 | 242 | −21.63% | −28.98% |
| Mainland China | Bull | 2025-01-02 to 2025-12-31 | CSI 300 | 243 | +17.66% | −10.49% |
| Mainland China | Mixed | 2024-01-02 to 2024-12-31 | CSI 300 | 242 | +14.68% | −14.41% |
| United States | Bear | 2022-01-03 to 2022-12-30 | S&P 500 | 251 | −19.44% | −25.43% |
| United States | Bull | 2024-01-02 to 2024-12-31 | S&P 500 | 252 | +23.31% | −8.49% |
| United States | Mixed | 2025-01-02 to 2025-06-30 | S&P 500 | 122 | +5.50% | −18.90% |
| Hong Kong | Bear | 2022-01-03 to 2022-10-31 | Hang Seng Index | 204 | −37.23% | −41.17% |
| Hong Kong | Bull | 2025-01-02 to 2025-12-31 | Hang Seng Index | 246 | +27.77% | −19.95% |
| Hong Kong | Mixed | 2024-01-02 to 2024-12-31 | Hang Seng Index | 246 | +17.67% | −17.09% |

The price levels were checked using the project's Tencent index history
adapter. The chosen bull examples had gains above 15% and a gain-to-drawdown
ratio above 1.3. The bear examples lost more than 15%, with drawdowns above
20%. The mixed examples gained over the full window while experiencing a
drawdown of comparable or greater size. These windows are named stress
slices within the longer self-test ranges. Report their metrics alongside
the continuous multi-year results. Preserve capital and positions across
the continuous run and start with fresh capital for a standalone stress test.
[S&P DJI history](https://www.spglobal.com/spdji/en/documents/commentary/market-attributes-us-equities-202512.pdf)
[Hang Seng year-end report](https://www.hsi.com.hk/content/dam/wpb/hsil/en_hk/reports/content/20251231e.pdf)

## Self-test pools

| Size | Target | Default evaluation | Purpose |
| --- | ---: | --- | --- |
| Small | 12 securities per market | One calendar quarter, with optional one-month or bull, bear, and mixed slices | Check data loading, order execution, and report reopening |
| Medium | 120 securities per market | Five years, 2021–2025 | Examine sector coverage, net benchmark excess, rolling stability, and sensitivity to turnover and execution costs |
| Large | 300–500 securities per market | Twelve years, 2014–2025 | Assess multi-cycle robustness, capacity, portfolio concentration, and pre-launch readiness under execution stress |

Use sector-diversified baskets for small and medium pools. The large pool
uses CSI 300 or CSI 500 for mainland China, S&P 500 for the United States,
and a target of 300–500 members sampled from the Hang Seng Composite for
Hong Kong. The actual number follows dated eligible membership. Preserve
the applicable listing venue, class, currency, and market calendar.

For long runs, use eligibility known on each rebalance date. Preserve listings
whose names changed or that delisted during the study. Use prior liquidity
observations for medium-pool sampling and preserve sector coverage before
sorting within sectors. Label fixed baskets with the date on which their
membership was available. Show the data and membership coverage, actual counts
per rebalance, and any explicitly selected subset in the run record.

For trainable strategies, the default medium plan uses 2021–2022 for training,
2023 for validation, and 2024–2025 for evaluation. The large plan uses
2014–2019 for training, 2020–2021 for validation, and 2022–2025 for evaluation.
Add warm-up observations before evaluation and use the existing label-horizon
purge. Freeze configurations before the last evaluation stage. Compare saved
runs under the same sample and benchmark, including worse slippage and lower
participation. Report turnover, limit and liquidity rejections, and the gap
between target and executed weights for pre-launch review.
[CSI constituent rules](https://english.sse.com.cn/markets/indices/index/c/10798409/files/553b1a7fa7fe4107817c23263d6b38d2.pdf)
[S&P DJI index announcements](https://www.spglobal.com/spdji/en/documents/indexnews/announcements/20250307-1477251/1477251_march2025rebalance1500.pdf)
[Hang Seng Composite](https://www.hsi.com.hk/en-hk/indexes/all-indexes/index-details/?seriesCode=hsci)

## Paper replication pools

Provide a separate preset catalogue keyed by paper version and experiment
universe. Use the full eligible paper universe and its reported time split.
Record date precision, return label, features, preprocessing, benchmark,
corporate-action treatment, trading fees, and portfolio rules in a read-only
protocol view before starting a run.

| Preset | Evidence window | Universe | Forecast horizon |
| --- | --- | --- | --- |
| AlphaAgent | Train 2015–2019, validate 2020, study test 2021 through January 2025 at month precision | CSI 500 and S&P 500 | Next-day |
| QuantaAlpha | Train 2016–2020, validate 2021, test 2022-01-01 to 2025-12-26 | CSI 300, CSI 500, and S&P 500 | Next-day |
| RICE-Alpha | Warm up in 2023, evaluate 2024-01-02 to 2026-03-30 | Nasdaq-100 and Hang Seng Index | Five sessions from the next open |
| CogAlpha Hong Kong | Train 2011–2019, validate 2020, test 2021-01-01 to 2025-12-01 | Hang Seng Index and Hang Seng Composite | Ten sessions |
| CogAlpha CSI 300 horizon comparison | Train 2011–2019, validate 2020, test 2021-01-01 to 2024-12-01 | CSI 300 | Ten and thirty sessions |

Preserve the reported study dates and the paper's labeling convention. An
end stated only as a month is shown as month precision. When a run needs an
exact last session, display the exchange session boundary chosen and retain
it with the run. AlphaAgent's main comparison table ends in December 2024.
Show that date separately from the January 2025 endpoint in its dataset
description, and bind the published metric reference to the main table dates.
For RICE-Alpha, keep the warm-up and scoring windows as its own protocol.
Record any substitution in coverage, inputs, model, or fees as a protocol
deviation. Use the status `protocol-aligned` for runs with the stated data
and settings, `partial replication` for documented deviations, and
`data required` for missing inputs. Compare results with the paper's reported
IC, RankIC, excess returns, drawdown, and metric-specific conventions where
available. Report differences and the recorded data digest.
[AlphaAgent](https://arxiv.org/html/2502.16789v2)
[QuantaAlpha](https://arxiv.org/html/2602.07085v1)
[RICE-Alpha](https://arxiv.org/html/2609.34004v1)
[CogAlpha](https://arxiv.org/html/2511.18850v4)

## Grouped selection and preview

Use the same picker across the strategy and research pages. Start with a
category. Existing pools include market directories, watchlists, saved pools,
and native Qlib sources when applicable. The quick workflow pool has its own
category. For self-tests, select the size and historical period. For paper
replication, select the paper and its index in the current market.

Show the purpose and configured scope before loading candidates. A preview
includes the reference benchmark, study dates, and any known data requirement
or engine limit. Paper previews also link to the source and show the forecast
horizon and study splits. Use the loaded list to report actual coverage and
the available count.

## Implementation and acceptance

1. Add the self-test and paper preset catalogues to the shared pool picker.
   Preview market, dataset coverage, membership dates, effective engine,
   selected benchmark, and expected scope before applying a preset.
2. Add a prepared history path for the medium and large pools. The workshop's
   existing limit is 200 symbols. Existing research JSON imports are limited
   to 100 symbols and 150,000 rows. Use partitioned history through the
   existing Parquet and DuckDB market lake, record data version and membership
   intervals in the immutable experiment manifest, and validate storage,
   memory, and job duration on a large real cohort. Maintain current engine
   limits until the new path passes those checks.
3. Route compatible runs to ordinary and quick backtest, graphical workshop,
   and Qlib workflows. Start Hong Kong verification with the cash-equity
   engine. Workshop and guided Qlib currently support mainland and U.S.
   configurations. Show the compatible routes and prepare separate acceptance
   before marking any other route available.
4. Persist the preset version, membership or basket evidence, period and
   split, cost assumptions, and benchmark alongside each saved run. Expose
   the fields in historical comparison, including the reference metrics and
   differences for paper runs.
5. Verify a real small run in each market, a five-year medium run, and a
   representative full-size large run. Measure history preparation, first
   progress feedback, execution duration, disk and memory use, and result
   reopening after restart. Audit at least one protocol-aligned paper
   baseline when its input data is available. Record coverage and applicable
   limits for each preset.

## Local storage and coverage

The application resolves the cache under the configured data root, with
`data/research_presets` as the default. It stores a checksummed, versioned pool
manifest at first selection and materializes each missing OHLCV partition at
the first relevant run. Concurrent runs share file locks. A rerun uses saved
partitions, and a changed date range can reuse the original archive files. A
failed remote request surfaces a retriable error. The cache is excluded from
Git and can reside on a separate persistent drive.

The implemented public source is the pinned HistoricalIndexPrices archive.
It ends on August 22, 2025. Start and end observations describe coverage. They
are used as a proxy for cohort selection, with the real member count and the
proxy recorded in the saved manifest. Parquet partitions use a dedicated
local cache. The ordinary engine reads these partitions directly. The workshop
uses the same cache within its current cap. Qlib uses its registered dataset
after intersecting the candidate universe. The Hang Seng Composite requires
a supplied archive. A portfolio backed by the public archive is marked as
partial replication until the relevant input data and protocol can be matched.
[Reference archive](https://github.com/AndyLongest/HistoricalIndexPrices)
