# Methodology, assumptions and attribution logic

## 1. Business question
Which channels and campaigns actually create revenue, how much credit each touchpoint deserves, and how a fixed budget should be moved to get more conversions and revenue.

## 2. Data sources and why they were chosen
No dataset was provided with the brief, so two **real, public** datasets are combined. They are kept in separate modules because their units differ.

| | A. Google Analytics 360 sample | B. Criteo Attribution Modeling for Bidding |
|---|---|---|
| What | Google Merchandise Store web sessions (obfuscated real data) | Real display-advertising impression logs |
| Size | 401,589 sessions (401,112 after de-duplication), 296,530 users, 1 May–15 Oct 2018 | 16,468,027 impressions, 675 campaigns, 30 days |
| Has | channel grouping, source/medium, campaign, device, transactions, revenue (USD) | clicks, cost, conversions, Criteo-attributed conversions, cost-per-order |
| Lacks | **cost / impressions** | real currency (cost and CPO are transformed), channel mix |
| Used for | channel performance, journeys, 7 attribution models, CLV, GA campaign ranking | CTR / CPC / CPA / ROAS-index campaign efficiency and quintile reallocation |
| Source / licence | Kaggle *Google Analytics Customer Revenue Prediction* (`test_v2.csv`), from Google's BigQuery GA360 sample; governed by Kaggle competition and Google terms. Raw data is not redistributed. | Diemert, Meynet, Galland & Lefortier, *Attribution Modeling Increases Efficiency of Bidding in Display Advertising*, AdKDD 2017. **CC BY-NC-SA 4.0**. Derived tables in `outputs/` keep this licence. |

## 3. Cleaning and definitions
* **De-duplication:** 477 duplicate `fullVisitorId_visitId` keys are dropped.
* **Conversion** = a session with ≥ 1 transaction **and** revenue > 0. 1,700 sessions have transactions without revenue (1,637 of them Direct). Counting them would inflate Direct's conversion rate about 3.5x and break AOV and ROAS, so they are excluded and logged in `qa_zero_revenue_transactions`.
* **Channel** = GA `channelGrouping`. Caveat: 35,210 "Referral" sessions have their source masked as `(direct)` in the public export, and they hold $236k of revenue (`qa_referral_masked_source`).
* Revenue = `totals.transactionRevenue` / 10⁶ (USD, excluding tax and shipping).

## 4. Journeys
* Touchpoint = session. A user's sessions are ordered by start time.
* A converting journey ends at a purchase session; the next session starts a new journey.
* **30-day lookback** (the Google Ads / GA default click window): earlier touches are dropped.
* Sessions after the last purchase form a non-converting journey (needed by the Markov null state).
* Result: 298,623 journeys, 4,586 of them converting. 49.4% of conversions need more than one session, but only 11.2% involve more than one channel.

## 5. Attribution models
| Model | Weight for touch *i* of *n* | Why include it |
|---|---|---|
| First-touch | 1 if i = 1 | Discovery view |
| Last-touch | 1 if i = n | Platform and GA default; used for reconciliation |
| Linear | 1/n | Neutral baseline |
| Time-decay | 2^(−d/7), d = days before conversion, normalised | Recency matters; a 7-day half-life matches a merch purchase cycle |
| Position-based | 40% first, 40% last, 20% split over the middle (1 touch = 100%, 2 touches = 50/50) | Credits both introducer and closer |
| **Markov chain** | First-order chain over (start) → channels → (conversion / null). Removal effect RE_c = 1 − P(conv \| c removed) / P(conv), solved exactly via the absorbing-chain fundamental matrix. Each converting journey's conversion and revenue is split across its *distinct* channels in proportion to RE_c. | Data-driven and order-aware. The path-level split keeps single-channel journeys with their channel. |
| **Shapley value** | Exact Shapley over 2⁷ coalitions with v(S) = conversions (or revenue) of journeys whose channel set ⊆ S (Zhao et al., 2018) | Data-driven, fair-division axioms, sums exactly to the total |

QA: every model distributes exactly 4,586 conversions (`qa_attribution_weights`).

**Recommended standard:** budget on **Shapley** (stable, axiomatic), monitor **Markov** as a challenger (a large gap signals channels whose value depends on sequencing), and keep **last-touch** for reconciling with ad platforms. Paid-channel ROI is always reported as a range across models.

## 6. Cost, ROAS, CPA, CAC (spend scenario)
GA has no cost data, so spend for paid channels is **derived** and labelled as a scenario:

| Channel | Cost model | Low | **Base** | High | Source |
|---|---|---|---|---|---|
| Paid Search | CPC × paid sessions | $0.66 | **$1.31** | $2.32 | Base: median DTC search CPC, Top Growth Marketing (Nov 2026); low: WordStream Shopping average (2019); high: WordStream all-industry search average (2016). All as summarised at photta.app/blog/google-ads-cost |
| Display | CPC-equivalent × sessions | $0.28 | **$0.55** | $2.64 | Base: $2.54 GDN CPM ÷ 0.46% CTR (admanage.ai/blog/google-display-network-cpm); low: base × 0.5 (analyst); high: WordStream display CPC, apparel (wordstream.com/blog/display-video-ads-benchmarks) |
| Affiliates | commission × last-click revenue | 5% | **10%** | 15% | Analyst assumption (typical band) |

* Organic, Direct, Referral and Social have no media cost in the data, so ROAS is not defined for them; their value is shown through attribution and CLV.
* **Break-even CPC** (attributed revenue ÷ paid sessions) needs no cost assumption and is the key decision number.
* CAC = spend ÷ (attributed conversions × channel share of first purchases).
* Benchmarks from 2016–2026 are applied to 2018 traffic. Treat absolute ROAS as indicative. Rankings within a channel do not depend on CPC.

## 7. CLV
Acquisition channel = channel of a customer's first observed session. CLV₁₂ = AOV × (1 + repeat orders × 365 / days observed after first purchase) × **40% gross margin (assumption)**.

## 8. Campaign efficiency (Criteo)
For campaigns with ≥ 1,000 clicks (579 of 675): CTR, CPC, CPM, CVR (attributed conversions ÷ clicks), CPA, value (mean CPO per attributed conversion, summed) and ROAS index (value ÷ cost). Composite efficiency score = 40% ROAS percentile + 30% CPA percentile (lower is better) + 20% value-contribution percentile + 10% CTR percentile, then quintiles. CTR (about 36%) is inflated by Criteo's sub-sampling of non-clicked impressions, so it is used for comparison only.

## 9. Budget reallocation
Budget-neutral. The response curve assumes outcome ∝ spend^β, with β = 0.6 as the base and 0.4 / 0.8 as sensitivity (diminishing returns, typical of media-mix response estimates).
* **GA paid search:** ROAS < 0.5 → keep 20% (learning budget). ROAS ≥ 1.5 with ≥ 10 conversions → *Scale*, receiving the freed budget pro rata. Everything else is unchanged.
* **Criteo:** Q5 −50%, Q4 −25%, freed budget to Q1–Q2 pro rata.

## 10. Limitations
Cookie-level journeys (cross-device paths are missed); obfuscated public export; derived GA cost; Criteo transformed units; attribution is correlational. Before large shifts, validate with geo or holdout lift tests and real cost import.
