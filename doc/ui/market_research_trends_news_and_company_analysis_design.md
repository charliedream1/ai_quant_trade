# Market Trends, News Ranking, and Company Analysis

Date 2026-11-27 (UTC+08:00).

## Existing controls

Restore the quote query beside the board filters and technical analysis beside
the chart period. Both controls were hidden by a class intended for route
inputs. Their existing callbacks remain the execution entry points. Keep the
page-level AI report action distinct from the local technical analysis action.

## Market trend

Add a benchmark history chart to Market Analysis. Offer indices appropriate
to the selected market and a bounded date range. Use closing levels for a
single index and normalized returns when comparing indices. Show the source
and latest observation. Load the chart, index quotes, and sector results
independently. Treat each failure as a section-level error with its own retry.

## Market news

Offer sort orders for latest publication and market importance. Keep provider
read counts or popularity values when supplied, and show the provider and its
units. Use a separately labeled importance score based on the available
transmission channels, publication time, and independent source coverage.
Count near-duplicate articles once per source, highlight the highest-scoring
stories, and show the reasons for the score. The current feed stores neither
read counts nor an upstream popularity score.

Offer document frequency, weighted TF-IDF, and BGE-assisted semantic extraction
for keywords. Reuse the existing tokenizer and optional BGE integration.
Keyword computation uses the same filtered and deduplicated news window
regardless of list sort order. Present news before keyword analysis finishes.
Show the selected method, sample size, and any model fallback.

## Company information and financial tables

Read company introductions and primary activities from attributed company or
exchange disclosures where available. Show the legal name, exchange, listing
date, industry, and company location, with a link to the source. Retain the
existing valuation snapshot and show missing fields explicitly. Verify coverage
separately for mainland and Hong Kong listings.
[Shanghai Stock Exchange company overview](https://www.sse.com.cn/assortment/stock/list/info/company/index.shtml?COMPANY_CODE=600519) ·
[HKEX issuer disclosures](https://www.hkexnews.hk/homelcicontentsearch.html)

Apply financial color scales to changes in the same metric over time or
comparisons with a compatible peer group. Separate signed changes from
absolute values. Preserve units, zero values, and missing values. Keep
readability in both themes and include a legend for each scale.

## Relationship graph responsiveness

Record tab-to-controls time separately from graph generation, the first
visible progress, rendering, and navigation while a source is stalled.
Keep the initial tab small. Start rule queries or CLI work from the user's
explicit action, defer large graph and evidence sections, and stop hidden
polling. Reuse page-owned cancellation and reject stale results after a tab,
market, or security change.

The initial Chromium probe with controlled data showed graph controls in
0.33 seconds and returned to Fundamentals in 0.12 seconds. Reproduce the
reported stall with both configured graph modes, public data, rapid security
switches, and stalled dependencies before attributing it to tab mounting.

## Acceptance

Verify index dates, missing history, market switching, news ranking reasons,
each keyword method, profile sources, and financial colors in Chromium.
Measure graph cold and warm navigation, test cancellation against delayed
sources, and confirm late results cannot overwrite the next view. Exercise
the two restored controls through real browser clicks. Save desktop and
narrow-screen screenshots and run the applicable builds and checks.

The implementation uses Tencent closing series and Eastmoney F10 company
profiles. The source checks returned 22 closing observations for the Shanghai
Composite, Hang Seng Index, and Dow Jones Industrial Average and retrieved the
profiles of Kweichow Moutai and Tencent Holdings. Chromium exercised the live
Shanghai and Moutai views. A delayed model graph fixture confirmed that
leaving the tab cancels the active job and promptly opens Fundamentals.
