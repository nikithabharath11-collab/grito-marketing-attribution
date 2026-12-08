-- =====================================================================
-- 08_spend_roi.sql | Channel ROI under a TRANSPARENT spend scenario
-- The GA export has no cost data. Media spend for paid channels is
-- DERIVED = paid sessions x assumed cost per click (1 paid session ~ 1
-- paid click). Every assumption is a row below; change it and re-run.
-- Organic Search, Direct, Referral and Social carry no media cost in this
-- dataset, so ROAS/CAC are reported only for paid channels.
-- =====================================================================
CREATE OR REPLACE TABLE dim_cost_assumptions AS
SELECT * FROM (VALUES
  ('Paid Search', 'CPC', 0.66, 1.31, 2.32,
   'base: median DTC search CPC $1.31 (Top Growth Marketing, 2026); low: $0.66 WordStream Shopping avg (2019); high: $2.32 WordStream all-industry search avg (2016) - all as summarised at photta.app/blog/google-ads-cost'),
  ('Display',     'CPC-equivalent', 0.28, 0.55, 2.64,
   'base: $2.54 GDN CPM / 0.46% display CTR = $0.55 (admanage.ai/blog/google-display-network-cpm); low: base x 0.5 (analyst); high: $2.64 WordStream display CPC, apparel (wordstream.com/blog/display-video-ads-benchmarks)'),
  ('Affiliates',  'commission % of revenue', 0.05, 0.10, 0.15,
   'ANALYST ASSUMPTION: typical affiliate commission band 5-15% of attributed revenue')
) t(channel, cost_model, unit_cost_low, unit_cost_base, unit_cost_high, source);

CREATE OR REPLACE TABLE mart_channel_spend AS
SELECT k.channel, k.sessions, a.cost_model,
       CASE WHEN a.cost_model = 'commission % of revenue'
            THEN round(m.rev_last_touch * a.unit_cost_base, 2)   -- commissions are paid on last-click sales
            ELSE round(k.sessions * a.unit_cost_base, 2) END AS spend_base,
       CASE WHEN a.cost_model = 'commission % of revenue'
            THEN round(m.rev_last_touch * a.unit_cost_low, 2)
            ELSE round(k.sessions * a.unit_cost_low, 2) END  AS spend_low,
       CASE WHEN a.cost_model = 'commission % of revenue'
            THEN round(m.rev_last_touch * a.unit_cost_high, 2)
            ELSE round(k.sessions * a.unit_cost_high, 2) END AS spend_high
FROM mart_channel_kpis k
JOIN dim_cost_assumptions a USING (channel)
JOIN mart_attribution_all m USING (channel);

-- ROAS / CPA / CAC per paid channel for every attribution model (base spend)
CREATE OR REPLACE TABLE mart_paid_roi AS
WITH nv AS (
    SELECT channel, first_purchases::DOUBLE / (first_purchases + repeat_purchases) AS new_share
    FROM mart_new_vs_repeat
), long AS (
    UNPIVOT mart_attribution_all
    ON conv_last_touch, conv_first_touch, conv_linear, conv_time_decay, conv_position_based, conv_markov, conv_shapley
    INTO NAME model VALUE conversions
), rev AS (
    UNPIVOT mart_attribution_all
    ON rev_last_touch, rev_first_touch, rev_linear, rev_time_decay, rev_position_based, rev_markov, rev_shapley
    INTO NAME model VALUE revenue
)
SELECT s.channel,
       replace(l.model, 'conv_', '')                       AS model,
       s.spend_base,
       round(l.conversions, 1)                             AS attributed_conversions,
       round(r.revenue, 2)                                 AS attributed_revenue,
       round(r.revenue / s.spend_base, 2)                  AS roas,
       round(s.spend_base / l.conversions, 2)              AS cpa_usd,
       round(s.spend_base / (l.conversions * nv.new_share), 2) AS cac_usd,
       round((r.revenue - s.spend_base) / s.spend_base * 100, 1) AS media_roi_pct
FROM mart_channel_spend s
JOIN long l ON l.channel = s.channel
JOIN rev  r ON r.channel = s.channel AND replace(r.model, 'rev_', '') = replace(l.model, 'conv_', '')
JOIN nv ON nv.channel = s.channel
ORDER BY s.channel, model;

-- Assumption-free view: what could we AFFORD to pay per click?
--   break-even CPC        = Markov-attributed revenue / paid sessions   (ROAS = 1)
--   margin break-even CPC = break-even CPC x gross margin (40%)          (profit = 0)
CREATE OR REPLACE TABLE mart_break_even_cpc AS
SELECT k.channel, k.sessions,
       round(m.rev_markov / k.sessions, 3)                                      AS break_even_cpc_usd,
       round(m.rev_markov / k.sessions * (SELECT gross_margin FROM dim_clv_assumptions), 3) AS margin_break_even_cpc_usd,
       a.unit_cost_low, a.unit_cost_base, a.unit_cost_high
FROM mart_channel_kpis k
JOIN mart_attribution_all m USING (channel)
LEFT JOIN dim_cost_assumptions a USING (channel)
WHERE k.channel <> 'Other'
ORDER BY break_even_cpc_usd DESC;

-- ROAS sensitivity to the CPC assumption (Markov-attributed revenue)
CREATE OR REPLACE TABLE mart_roas_sensitivity AS
SELECT s.channel,
       round(m.rev_markov / s.spend_low, 2)  AS roas_at_low_cost,
       round(m.rev_markov / s.spend_base, 2) AS roas_at_base_cost,
       round(m.rev_markov / s.spend_high, 2) AS roas_at_high_cost
FROM mart_channel_spend s JOIN mart_attribution_all m USING (channel);
