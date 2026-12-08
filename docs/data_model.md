# Data model

All tables live in one DuckDB file (`data/grito.duckdb`, not committed). They are built in order by `src/run_pipeline.py`.

```
raw_ga_full ──► stg_sessions ──► int_touchpoints ──► int_journeys ──┬─► mart_path_length / mart_top_paths / mart_time_to_convert
                     │                 │                            ├─► int_touch_weights ─► mart_attribution_rules ─┐
                     │                 │                            ├─► int_markov_transitions ─► (Python) int_markov_removal ─┤
                     │                 │                            └─► int_channel_sets ─► (Python) int_shapley ──────────────┤
                     │                 └─► int_markov_path_weights ◄───────────────────────────────────────────────────────┘
                     │                                   └─► mart_attribution_all ─► mart_paid_roi / mart_break_even_cpc / mart_roas_sensitivity
                     ├─► mart_channel_kpis / mart_channel_monthly / mart_channel_device
                     ├─► mart_campaigns_ga ─► mart_realloc_ga / mart_realloc_ga_summary
                     └─► int_customers ─► mart_clv_by_channel / mart_new_vs_repeat
raw_criteo ──► stg_impressions ──► int_criteo_conversions ──► mart_campaigns_criteo ──► mart_campaign_ranking ──► mart_quintile_summary / mart_realloc_criteo
dim_cost_assumptions, dim_clv_assumptions, dim_response  (every assumption, editable)
qa_zero_revenue_transactions, qa_referral_masked_source, qa_attribution_weights  (data-quality checks)
```

## Core tables

| Table | Grain | Key | Main columns | Built in |
|---|---|---|---|---|
| `stg_sessions` | one GA session | `session_id` = fullVisitorId_visitId | user_id, session_ts (UTC), channel (GA channelGrouping), source, medium, campaign, device, country, pageviews, bounce, new_visit, transactions, revenue_usd, is_conversion | `00_staging.sql` |
| `stg_impressions` (view) | one Criteo display impression | (none) | user_id, campaign_id, is_click, conversion_id, conversion_attributed, cost, cpo | `00_staging.sql` |
| `int_touchpoints` | session within a journey | journey_id + pos | journey_seq, pos, path_len, days_before_conversion, journey_converted | `02_journeys.sql` |
| `int_journeys` | one journey (sessions up to and including a purchase, 30-day lookback) | `journey_id` = user_id#journey_seq | converted, revenue_usd, path, path_list, channel_set, journey_days | `02_journeys.sql` |
| `int_touch_weights` | touch in a converting journey | journey_id + pos | w_first, w_last, w_linear, w_decay, w_position | `03_attribution_rules.sql` |
| `int_markov_transitions` | state pair | from_state, to_state | n (count) | `04_markov_inputs.sql` |
| `int_channel_sets` | unique set of channels in a journey | channel_set | journeys, conversions, revenue_usd | `04_markov_inputs.sql` |
| `int_markov_removal` / `int_shapley` | channel | channel | removal_effect / conv_shapley, rev_shapley | `src/attribution.py` |
| `mart_attribution_all` | channel | channel | conv_* and rev_* for 7 models | `04b_data_driven_allocation.sql` |
| `int_customers` | customer (≥ 1 revenue conversion) | user_id | orders, revenue_usd, first_order_ts, acquisition_channel, days_observed | `07_clv.sql` |
| `mart_campaigns_criteo` | Criteo campaign | campaign_id | impressions, clicks, cost, conversions, value, ctr_pct, cpc, cpm, cvr_pct, cpa, roas_index | `06_campaigns_criteo.sql` |
| `mart_campaign_ranking` | campaign with ≥ 1,000 clicks | campaign_id | percentile ranks, efficiency_score, quintile | `06_campaigns_criteo.sql` |

## KPI dictionary

| KPI | Formula | Where |
|---|---|---|
| Conversion rate (CR) | converting sessions / sessions (GA); attributed conversions / clicks (Criteo CVR) | `mart_channel_kpis`, `mart_campaigns_criteo` |
| AOV | revenue / transactions | `mart_channel_kpis` |
| CTR | clicks / impressions | Criteo only (GA has no impressions) |
| CPC | cost / clicks (Criteo); assumed CPC per paid session (GA scenario) | `mart_campaigns_criteo`, `dim_cost_assumptions` |
| ROAS | attributed revenue / spend (GA); value / cost = ROAS index (Criteo) | `mart_paid_roi`, `mart_campaigns_criteo` |
| CPA | spend / attributed conversions | `mart_paid_roi`, `mart_campaigns_criteo` |
| CAC | spend / attributed **new-customer** conversions (attributed conversions × channel first-purchase share) | `mart_paid_roi` |
| Break-even CPC | Markov-attributed revenue / paid sessions (the CPC at which ROAS = 1) | `mart_break_even_cpc` |
| CLV (12 m, margin) | AOV × expected 12-month orders × gross margin | `mart_clv_by_channel` |
