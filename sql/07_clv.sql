-- =====================================================================
-- 07_clv.sql | Customer value & acquisition cohorts
--   customer            = user with >= 1 revenue conversion in window
--   acquisition channel = channel of the user's FIRST observed session
--   observed value      = revenue in the 168-day window
--   CLV (12m, margin)   = AOV x expected orders in 12 months x gross margin
--     expected orders   = 1 + repeat orders annualised by the time each
--                         customer was observable after first purchase
--     gross margin      = 40% (ASSUMPTION, typical branded-merch margin;
--                         change in assumptions table below)
-- =====================================================================
CREATE OR REPLACE TABLE dim_clv_assumptions AS
SELECT 0.40 AS gross_margin, DATE '2018-10-15' AS window_end;

CREATE OR REPLACE TABLE int_customers AS
WITH first_touch AS (
    SELECT user_id, arg_min(channel, session_ts) AS acquisition_channel, min(session_ts) AS first_seen_ts
    FROM stg_sessions GROUP BY user_id
), orders AS (
    SELECT user_id,
           count(*)                          AS orders,
           sum(revenue_usd)                  AS revenue_usd,
           min(session_ts)                   AS first_order_ts
    FROM stg_sessions WHERE is_conversion GROUP BY user_id
)
SELECT o.*, f.acquisition_channel, f.first_seen_ts,
       greatest(date_diff('day', o.first_order_ts::DATE, (SELECT window_end FROM dim_clv_assumptions)), 1) AS days_observed
FROM orders o JOIN first_touch f USING (user_id);

CREATE OR REPLACE TABLE mart_clv_by_channel AS
WITH a AS (SELECT * FROM dim_clv_assumptions)
SELECT acquisition_channel,
       count(*)                                              AS customers,
       sum(orders)                                           AS orders,
       round(sum(revenue_usd), 2)                            AS revenue_usd,
       round(sum(revenue_usd) / sum(orders), 2)              AS aov_usd,
       round(sum(orders)::DOUBLE / count(*), 3)              AS orders_per_customer,
       round(100.0 * sum((orders > 1)::INT) / count(*), 2)   AS repeat_customer_pct,
       round(sum(revenue_usd) / count(*), 2)                 AS observed_value_per_customer,
       -- annualised repeat orders, capped at 365 days of exposure
       round(avg(1 + (orders - 1) * 365.0 / days_observed), 3) AS expected_orders_12m,
       round(sum(revenue_usd) / sum(orders)
             * avg(1 + (orders - 1) * 365.0 / days_observed)
             * any_value(a.gross_margin), 2)                 AS clv_12m_margin_usd
FROM int_customers, a
GROUP BY acquisition_channel
ORDER BY customers DESC;

-- share of conversions that are a customer's first purchase (new-customer share)
CREATE OR REPLACE TABLE mart_new_vs_repeat AS
SELECT s.channel,
       sum((s.session_ts = c.first_order_ts)::INT) AS first_purchases,
       sum((s.session_ts > c.first_order_ts)::INT) AS repeat_purchases
FROM stg_sessions s JOIN int_customers c USING (user_id)
WHERE s.is_conversion
GROUP BY s.channel ORDER BY first_purchases DESC;
