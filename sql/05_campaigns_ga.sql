-- =====================================================================
-- 05_campaigns_ga.sql | Campaign performance - GA paid campaigns
-- (Google Ads "AW - *" search campaigns, display, affiliate promo)
-- Campaign = trafficSource.campaign on paid channels; organic/direct
-- traffic has campaign '(not set)' and is excluded here.
-- =====================================================================
CREATE OR REPLACE TABLE mart_campaigns_ga AS
SELECT
    campaign,
    channel,
    count(*)                                                    AS sessions,
    sum(new_visit)                                              AS new_users,
    sum(is_conversion::INT)                                     AS conversions,
    round(sum(revenue_usd), 2)                                  AS revenue_usd,
    round(100.0 * sum(is_conversion::INT) / count(*), 3)        AS cr_pct,
    round(sum(revenue_usd) / count(*), 3)                       AS revenue_per_session,
    round(100.0 * sum(bounce) / count(*), 1)                    AS bounce_rate_pct
FROM stg_sessions
WHERE campaign NOT IN ('(not set)', '(direct)')
  AND channel IN ('Paid Search', 'Display', 'Affiliates')
GROUP BY ALL
HAVING count(*) >= 100           -- volume floor so rankings are not noise
ORDER BY revenue_usd DESC;
