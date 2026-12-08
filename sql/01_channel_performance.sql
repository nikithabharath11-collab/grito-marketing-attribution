-- =====================================================================
-- 01_channel_performance.sql | Session-level (GA last-interaction view)
-- KPI definitions
--   CR (session)  = converting sessions / sessions
--   AOV           = revenue / transactions
--   RPS           = revenue per session
--   Bounce rate   = bounced sessions / sessions
-- =====================================================================
CREATE OR REPLACE TABLE mart_channel_kpis AS
SELECT
    channel,
    count(*)                                         AS sessions,
    count(DISTINCT user_id)                          AS users,
    sum(new_visit)                                   AS new_users,
    sum(is_conversion::INT)                          AS converting_sessions,
    sum(CASE WHEN is_conversion THEN transactions ELSE 0 END) AS transactions,
    round(sum(revenue_usd), 2)                       AS revenue_usd,
    round(100.0 * sum(is_conversion::INT) / count(*), 3)          AS cr_pct,
    round(sum(revenue_usd) / nullif(sum(CASE WHEN is_conversion THEN transactions ELSE 0 END), 0), 2) AS aov_usd,
    round(sum(revenue_usd) / count(*), 3)                         AS revenue_per_session,
    round(100.0 * sum(bounce) / count(*), 1)                      AS bounce_rate_pct,
    round(avg(pageviews), 2)                                      AS avg_pageviews,
    round(100.0 * sum(revenue_usd) / sum(sum(revenue_usd)) OVER (), 2) AS revenue_share_pct,
    round(100.0 * count(*) / sum(count(*)) OVER (), 2)            AS session_share_pct
FROM stg_sessions
GROUP BY channel
ORDER BY revenue_usd DESC;

-- Monthly acquisition trend by channel
CREATE OR REPLACE TABLE mart_channel_monthly AS
SELECT
    date_trunc('month', session_date)::DATE AS month,
    channel,
    count(*)                                AS sessions,
    sum(new_visit)                          AS new_users,
    sum(is_conversion::INT)                 AS conversions,
    round(sum(revenue_usd), 2)              AS revenue_usd
FROM stg_sessions
GROUP BY ALL
ORDER BY month, channel;

-- Device x channel conversion matrix
CREATE OR REPLACE TABLE mart_channel_device AS
SELECT channel, device,
       count(*) AS sessions,
       sum(is_conversion::INT) AS conversions,
       round(100.0 * sum(is_conversion::INT) / count(*), 3) AS cr_pct
FROM stg_sessions
GROUP BY ALL
ORDER BY channel, device;
