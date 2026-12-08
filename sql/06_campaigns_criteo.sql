-- =====================================================================
-- 06_campaigns_criteo.sql | Paid-media campaign efficiency with REAL
-- impression, click and cost logs (Criteo display, 675 campaigns).
-- Cost and CPO are Criteo-transformed units (monotonic proxy for money):
-- ratios (CPC, CPA, ROAS index) are comparable across campaigns, but are
-- NOT dollars.
--   CTR        = clicks / impressions
--   CPC        = cost / clicks
--   CVR        = attributed conversions / clicks
--   CPA (=CAC) = cost / attributed conversions
--   Value      = sum of CPO over attributed conversions (what the
--                advertiser pays per order = revenue to the channel)
--   ROAS index = value / cost
-- =====================================================================
CREATE OR REPLACE TABLE int_criteo_conversions AS
SELECT campaign_id, conversion_id, avg(cpo) AS cpo   -- cpo varies by impression; use the mean per conversion
FROM stg_impressions
WHERE conversion_attributed AND conversion_id IS NOT NULL
GROUP BY ALL;

CREATE OR REPLACE TABLE mart_campaigns_criteo AS
WITH imp AS (
    SELECT campaign_id,
           count(*)                    AS impressions,
           sum(is_click::INT)          AS clicks,
           sum(cost)                   AS cost,
           count(DISTINCT user_id)     AS reached_users
    FROM stg_impressions GROUP BY campaign_id
), conv AS (
    SELECT campaign_id, count(*) AS attributed_conversions, sum(cpo) AS value
    FROM int_criteo_conversions GROUP BY campaign_id
)
SELECT i.campaign_id, impressions, clicks, reached_users,
       round(cost, 4)                                                   AS cost,
       coalesce(attributed_conversions, 0)                              AS conversions,
       round(coalesce(value, 0), 4)                                     AS value,
       round(100.0 * clicks / impressions, 3)                           AS ctr_pct,
       round(cost / nullif(clicks, 0), 6)                               AS cpc,
       round(1000.0 * cost / impressions, 5)                            AS cpm,
       round(100.0 * coalesce(attributed_conversions,0) / nullif(clicks,0), 3) AS cvr_pct,
       round(cost / nullif(attributed_conversions, 0), 5)               AS cpa,
       round(coalesce(value,0) / nullif(cost, 0), 3)                    AS roas_index
FROM imp i LEFT JOIN conv c USING (campaign_id);

-- Ranking universe: campaigns with enough volume to be judged
--   >= 1,000 clicks and cost above the 25th percentile
CREATE OR REPLACE TABLE mart_campaign_ranking AS
WITH eligible AS (
    SELECT * FROM mart_campaigns_criteo
    WHERE clicks >= 1000
), scored AS (
    SELECT *,
           percent_rank() OVER (ORDER BY roas_index)        AS pr_roas,
           percent_rank() OVER (ORDER BY cpa DESC NULLS FIRST) AS pr_cpa,   -- low CPA = high rank
           percent_rank() OVER (ORDER BY ctr_pct)           AS pr_ctr,
           percent_rank() OVER (ORDER BY value)             AS pr_value
    FROM eligible
)
SELECT *,
       -- composite efficiency score: 40% ROAS, 30% CPA, 20% revenue (value) contribution, 10% CTR
       round(100 * (0.4 * pr_roas + 0.3 * pr_cpa + 0.2 * pr_value + 0.1 * pr_ctr), 1) AS efficiency_score,
       ntile(5) OVER (ORDER BY 0.4 * pr_roas + 0.3 * pr_cpa + 0.2 * pr_value + 0.1 * pr_ctr DESC) AS quintile
FROM scored
ORDER BY efficiency_score DESC;

CREATE OR REPLACE TABLE mart_criteo_portfolio AS
SELECT count(*)                                        AS campaigns,
       sum(impressions)                                AS impressions,
       sum(clicks)                                     AS clicks,
       round(sum(cost), 3)                             AS cost,
       sum(conversions)                                AS conversions,
       round(sum(value), 3)                            AS value,
       round(100.0 * sum(clicks) / sum(impressions), 3) AS ctr_pct,
       round(sum(cost) / sum(clicks), 6)               AS cpc,
       round(100.0 * sum(conversions) / sum(clicks), 3) AS cvr_pct,
       round(sum(cost) / sum(conversions), 5)          AS cpa,
       round(sum(value) / sum(cost), 3)                AS roas_index
FROM mart_campaigns_criteo;

CREATE OR REPLACE TABLE mart_quintile_summary AS
SELECT quintile,
       count(*)                                         AS campaigns,
       round(sum(cost), 3)                              AS cost,
       round(100.0 * sum(cost) / sum(sum(cost)) OVER (), 1) AS cost_share_pct,
       sum(conversions)                                 AS conversions,
       round(sum(value), 3)                             AS value,
       round(100.0 * sum(clicks) / sum(impressions), 3) AS ctr_pct,
       round(sum(cost) / nullif(sum(conversions),0), 5) AS cpa,
       round(sum(value) / sum(cost), 3)                 AS roas_index
FROM mart_campaign_ranking GROUP BY quintile ORDER BY quintile;
