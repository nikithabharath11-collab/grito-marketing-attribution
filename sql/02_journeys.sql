-- =====================================================================
-- 02_journeys.sql | Customer journeys (multi-touch paths)
-- Journey rules (documented in docs/methodology.md):
--   * A touchpoint = one GA session, labelled with its GA channel.
--   * A user's sessions are ordered by session start time.
--   * A converting journey ends at a session with >= 1 transaction; the
--     next session starts a new journey (journey_seq increments).
--   * Lookback window: touchpoints more than 30 days before the journey's
--     conversion are dropped (industry-standard GA/Ads click window).
--   * Sessions after a user's last conversion form a non-converting journey.
-- =====================================================================
CREATE OR REPLACE TABLE int_touchpoints AS
WITH ordered AS (
    SELECT user_id, session_id, session_ts, channel, campaign, is_conversion, revenue_usd,
           row_number() OVER (PARTITION BY user_id ORDER BY session_ts, session_id) AS touch_idx
    FROM stg_sessions
), seq AS (
    SELECT *,
           -- number of conversions strictly before this session = journey number
           coalesce(sum(is_conversion::INT) OVER (PARTITION BY user_id ORDER BY touch_idx
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS journey_seq
    FROM ordered
), journey_end AS (
    SELECT *,
           user_id || '#' || journey_seq AS journey_id,
           max(CASE WHEN is_conversion THEN session_ts END) OVER (PARTITION BY user_id, journey_seq) AS conversion_ts,
           max(CASE WHEN is_conversion THEN revenue_usd END) OVER (PARTITION BY user_id, journey_seq) AS journey_revenue
    FROM seq
)
SELECT *,
       conversion_ts IS NOT NULL AS journey_converted,
       CASE WHEN conversion_ts IS NULL THEN NULL
            ELSE date_diff('second', session_ts, conversion_ts) / 86400.0 END AS days_before_conversion
FROM journey_end
-- 30-day lookback applies to converting journeys only
WHERE conversion_ts IS NULL OR session_ts >= conversion_ts - INTERVAL 30 DAY;

-- re-number touches inside each journey after the lookback filter
CREATE OR REPLACE TABLE int_touchpoints AS
SELECT *,
       row_number() OVER (PARTITION BY journey_id ORDER BY touch_idx) AS pos,
       count(*)     OVER (PARTITION BY journey_id)                    AS path_len
FROM int_touchpoints;

CREATE OR REPLACE TABLE int_journeys AS
SELECT
    journey_id,
    any_value(user_id)                                   AS user_id,
    any_value(journey_seq)                               AS journey_seq,
    bool_or(journey_converted)                           AS converted,
    coalesce(max(journey_revenue), 0)                    AS revenue_usd,
    count(*)                                             AS path_len,
    string_agg(channel, ' > ' ORDER BY pos)              AS path,
    list(channel ORDER BY pos)                           AS path_list,
    list_sort(list_distinct(list(channel)))              AS channel_set,
    min(session_ts)                                      AS first_touch_ts,
    max(session_ts)                                      AS last_touch_ts,
    date_diff('second', min(session_ts), max(session_ts)) / 86400.0 AS journey_days
FROM int_touchpoints
GROUP BY journey_id;

-- Path length distribution
CREATE OR REPLACE TABLE mart_path_length AS
SELECT CASE WHEN path_len >= 6 THEN '6+' ELSE path_len::VARCHAR END AS path_len_bucket,
       count(*)                                   AS journeys,
       sum(converted::INT)                        AS conversions,
       round(100.0 * sum(converted::INT) / count(*), 3) AS journey_cr_pct,
       round(sum(revenue_usd), 2)                 AS revenue_usd,
       round(100.0 * sum(converted::INT) / sum(sum(converted::INT)) OVER (), 2) AS share_of_conversions_pct
FROM int_journeys
GROUP BY 1 ORDER BY 1;

-- Top converting paths (by conversions) with path-level conversion rate
CREATE OR REPLACE TABLE mart_top_paths AS
SELECT path,
       count(*)                                   AS journeys,
       sum(converted::INT)                        AS conversions,
       round(100.0 * sum(converted::INT) / count(*), 3) AS path_cr_pct,
       round(sum(revenue_usd), 2)                 AS revenue_usd,
       round(sum(revenue_usd) / nullif(sum(converted::INT), 0), 2) AS revenue_per_conversion
FROM int_journeys
GROUP BY path
HAVING count(*) >= 30
ORDER BY conversions DESC
LIMIT 25;

-- Multi-touch paths only (>=2 touches) - the paths where attribution choices matter
CREATE OR REPLACE TABLE mart_top_multitouch_paths AS
SELECT path,
       count(*)                                   AS journeys,
       sum(converted::INT)                        AS conversions,
       round(100.0 * sum(converted::INT) / count(*), 3) AS path_cr_pct,
       round(sum(revenue_usd), 2)                 AS revenue_usd
FROM int_journeys
WHERE path_len >= 2
GROUP BY path
HAVING count(*) >= 30
ORDER BY conversions DESC
LIMIT 15;

-- Time to convert
CREATE OR REPLACE TABLE mart_time_to_convert AS
SELECT CASE WHEN path_len = 1          THEN '0 single session'
            WHEN journey_days < 1   THEN '1 multi-session, < 1 day'
            WHEN journey_days < 7   THEN '2 1-7 days'
            WHEN journey_days < 14  THEN '3 7-14 days'
            ELSE '4 14-30 days' END AS bucket,
       count(*) AS conversions,
       round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS share_pct
FROM int_journeys WHERE converted
GROUP BY 1 ORDER BY 1;
