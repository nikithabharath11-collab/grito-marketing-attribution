-- =====================================================================
-- 03_attribution_rules.sql | Rule-based multi-touch attribution
-- Each converting journey distributes 1 conversion (and its revenue)
-- across its touchpoints. Weights per touch (n = path length, pos 1..n):
--   first_touch    : 1 if pos = 1
--   last_touch     : 1 if pos = n
--   linear         : 1/n
--   time_decay     : 2^(-days_before_conversion / 7)  (7-day half-life), normalised
--   position_based : n=1 -> 1 ; n=2 -> 0.5/0.5 ; n>=3 -> 40% first, 40% last,
--                    20% split evenly across the middle touches (U-shaped)
-- =====================================================================
CREATE OR REPLACE TABLE int_touch_weights AS
WITH conv AS (
    SELECT t.*, j.revenue_usd AS jrev
    FROM int_touchpoints t JOIN int_journeys j USING (journey_id)
    WHERE j.converted
), raw AS (
    SELECT *,
        CASE WHEN pos = 1 THEN 1.0 ELSE 0 END                          AS w_first,
        CASE WHEN pos = path_len THEN 1.0 ELSE 0 END                   AS w_last,
        1.0 / path_len                                                 AS w_linear,
        pow(2.0, -greatest(days_before_conversion, 0) / 7.0)           AS w_decay_raw,
        CASE WHEN path_len = 1 THEN 1.0
             WHEN path_len = 2 THEN 0.5
             WHEN pos = 1 OR pos = path_len THEN 0.4
             ELSE 0.2 / (path_len - 2) END                             AS w_position
    FROM conv
)
SELECT *, w_decay_raw / sum(w_decay_raw) OVER (PARTITION BY journey_id) AS w_decay
FROM raw;

-- sanity: every model must hand out exactly one conversion per journey
CREATE OR REPLACE TABLE qa_attribution_weights AS
SELECT count(DISTINCT journey_id) AS converting_journeys,
       round(sum(w_first), 6) AS sum_first, round(sum(w_last), 6) AS sum_last,
       round(sum(w_linear), 6) AS sum_linear, round(sum(w_decay), 6) AS sum_decay,
       round(sum(w_position), 6) AS sum_position
FROM int_touch_weights;

CREATE OR REPLACE TABLE mart_attribution_rules AS
SELECT channel,
       round(sum(w_first), 2)              AS conv_first_touch,
       round(sum(w_last), 2)               AS conv_last_touch,
       round(sum(w_linear), 2)             AS conv_linear,
       round(sum(w_decay), 2)              AS conv_time_decay,
       round(sum(w_position), 2)           AS conv_position_based,
       round(sum(w_first * jrev), 2)       AS rev_first_touch,
       round(sum(w_last * jrev), 2)        AS rev_last_touch,
       round(sum(w_linear * jrev), 2)      AS rev_linear,
       round(sum(w_decay * jrev), 2)       AS rev_time_decay,
       round(sum(w_position * jrev), 2)    AS rev_position_based
FROM int_touch_weights
GROUP BY channel
ORDER BY conv_last_touch DESC;
