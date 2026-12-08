-- =====================================================================
-- 09_budget_reallocation.sql | Budget-neutral reallocation scenarios
-- Response curve (ASSUMPTION): outcome scales with spend^beta,
--   beta = 0.6 (diminishing returns; sensitivity 0.4 / 0.8 reported).
--   new_outcome = old_outcome x (new_spend / old_spend)^beta
-- Total budget is held constant in every scenario.
-- =====================================================================
CREATE OR REPLACE TABLE dim_response AS
SELECT * FROM (VALUES (0.4), (0.6), (0.8)) t(beta);

-- ---------- A. Criteo display portfolio (REAL cost & value logs) ----------
-- Rule: cut bottom quintile (Q5) by 50% and Q4 by 25%; redistribute the
-- freed budget to Q1-Q2 in proportion to their current cost.
CREATE OR REPLACE TABLE mart_realloc_criteo AS
WITH base AS (
    SELECT campaign_id, quintile, cost, conversions, value,
           CASE quintile WHEN 5 THEN 0.50 WHEN 4 THEN 0.75 ELSE 1.0 END AS keep_factor
    FROM mart_campaign_ranking
), freed AS (
    SELECT sum(cost * (1 - keep_factor)) AS freed_budget,
           sum(CASE WHEN quintile <= 2 THEN cost END) AS winners_cost
    FROM base
), plan AS (
    SELECT b.*,
           CASE WHEN quintile <= 2 THEN cost + f.freed_budget * cost / f.winners_cost
                ELSE cost * keep_factor END AS new_cost
    FROM base b, freed f
)
SELECT r.beta,
       round(sum(cost), 3)                                         AS budget_before,
       round(sum(new_cost), 3)                                     AS budget_after,
       round((SELECT freed_budget FROM freed), 3)                  AS budget_moved,
       round(100 * (SELECT freed_budget FROM freed) / sum(cost), 1) AS pct_budget_moved,
       sum(conversions)                                            AS conversions_before,
       round(sum(conversions * pow(new_cost / cost, r.beta)), 0)   AS conversions_after,
       round(sum(value), 3)                                        AS value_before,
       round(sum(value * pow(new_cost / cost, r.beta)), 3)         AS value_after,
       round(100 * (sum(conversions * pow(new_cost / cost, r.beta)) / sum(conversions) - 1), 1) AS conversions_uplift_pct,
       round(100 * (sum(value * pow(new_cost / cost, r.beta)) / sum(value) - 1), 1)             AS value_uplift_pct,
       round(sum(value) / sum(cost), 3)                            AS roas_before,
       round(sum(value * pow(new_cost / cost, r.beta)) / sum(new_cost), 3) AS roas_after
FROM plan, dim_response r
GROUP BY r.beta ORDER BY r.beta;

-- ---------- B. GA paid campaigns (spend = sessions x base CPC) ----------
-- Because every paid-search campaign uses the same CPC assumption, the
-- RANKING (revenue per session) is assumption-free; only absolute ROAS
-- depends on CPC.
CREATE OR REPLACE TABLE mart_realloc_ga AS
WITH c AS (
    SELECT g.campaign, g.channel, g.sessions, g.conversions, g.revenue_usd,
           round(g.sessions * a.unit_cost_base, 2) AS spend,
           g.revenue_usd / (g.sessions * a.unit_cost_base) AS roas
    FROM mart_campaigns_ga g JOIN dim_cost_assumptions a USING (channel)
    WHERE g.channel IN ('Paid Search', 'Display')
), tiered AS (
    -- Scale  : ROAS >= 1.5 AND >= 10 conversions (enough evidence to add budget)
    -- Optimise: ROAS 0.5-1.5, or high ROAS on < 10 conversions (keep budget, test)
    -- Cut    : ROAS < 0.5  -> keep only 20% of spend (retain a learning budget)
    SELECT *, CASE WHEN round(roas, 2) >= 1.5 AND conversions >= 10 THEN 'Scale'
                   WHEN round(roas, 2) >= 0.5 THEN 'Optimise'
                   ELSE 'Cut' END AS action,
              CASE WHEN round(roas, 2) >= 0.5 THEN 1.0
                   ELSE 0.2 END AS keep_factor
    FROM c
), freed AS (
    SELECT sum(spend * (1 - keep_factor)) AS freed,
           sum(CASE WHEN action = 'Scale' THEN spend END) AS scale_spend
    FROM tiered
)
SELECT t.campaign, t.channel, t.sessions, t.conversions, t.revenue_usd, t.spend,
       round(t.roas, 2) AS roas, t.action,
       round(CASE WHEN t.action = 'Scale' THEN t.spend + f.freed * t.spend / f.scale_spend
                  ELSE t.spend * t.keep_factor END, 2) AS new_spend,
       round(t.revenue_usd * pow((CASE WHEN t.action = 'Scale' THEN t.spend + f.freed * t.spend / f.scale_spend
                  ELSE t.spend * t.keep_factor END) / t.spend, 0.6), 2) AS projected_revenue
FROM tiered t, freed f
ORDER BY roas DESC;

CREATE OR REPLACE TABLE mart_realloc_ga_summary AS
SELECT r.beta,
       round(sum(spend), 2)             AS spend_before,
       round(sum(new_spend), 2)         AS spend_after,
       round(sum(CASE WHEN action = 'Cut' THEN spend - new_spend ELSE 0 END), 2) AS budget_moved,
       round(100 * sum(CASE WHEN action = 'Cut' THEN spend - new_spend ELSE 0 END) / sum(spend), 1) AS pct_budget_moved,
       sum(conversions)                 AS conversions_before,
       round(sum(conversions * pow(new_spend / spend, r.beta)), 1) AS conversions_after,
       round(sum(revenue_usd), 2)       AS revenue_before,
       round(sum(revenue_usd * pow(new_spend / spend, r.beta)), 2) AS revenue_after,
       round(100 * (sum(revenue_usd * pow(new_spend / spend, r.beta)) / sum(revenue_usd) - 1), 1) AS revenue_uplift_pct,
       round(sum(revenue_usd) / sum(spend), 2)        AS roas_before,
       round(sum(revenue_usd * pow(new_spend / spend, r.beta)) / sum(new_spend), 2) AS roas_after
FROM mart_realloc_ga, dim_response r
GROUP BY r.beta ORDER BY r.beta;
