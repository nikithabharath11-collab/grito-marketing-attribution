-- =====================================================================
-- 04b_data_driven_allocation.sql | Turn Markov removal effects into
-- conversions & revenue, then assemble the side-by-side model table.
-- int_markov_removal(channel, removal_effect) and int_shapley(channel,
-- conv_shapley, rev_shapley) are written by src/attribution.py.
-- Path-level Markov allocation: each converting journey's conversion and
-- revenue are split across the DISTINCT channels in that journey in
-- proportion to their global removal effects. A single-channel journey
-- therefore stays 100% with its channel, while cross-channel journeys are
-- shared by measured incremental importance.
-- =====================================================================
CREATE OR REPLACE TABLE int_markov_path_weights AS
WITH jc AS (
    SELECT DISTINCT t.journey_id, t.channel, j.revenue_usd
    FROM int_touchpoints t JOIN int_journeys j USING (journey_id)
    WHERE j.converted
)
SELECT jc.*, r.removal_effect,
       r.removal_effect / sum(r.removal_effect) OVER (PARTITION BY jc.journey_id) AS w_markov
FROM jc JOIN int_markov_removal r USING (channel);

CREATE OR REPLACE TABLE mart_attribution_all AS
WITH mk AS (
    SELECT channel, sum(w_markov) AS conv_markov, sum(w_markov * revenue_usd) AS rev_markov
    FROM int_markov_path_weights GROUP BY channel
)
SELECT r.channel,
       r.conv_last_touch, r.conv_first_touch, r.conv_linear, r.conv_time_decay, r.conv_position_based,
       round(mk.conv_markov, 2) AS conv_markov, round(s.conv_shapley, 2) AS conv_shapley,
       r.rev_last_touch, r.rev_first_touch, r.rev_linear, r.rev_time_decay, r.rev_position_based,
       round(mk.rev_markov, 2)  AS rev_markov,  round(s.rev_shapley, 2)  AS rev_shapley,
       round(m.removal_effect, 4) AS markov_removal_effect
FROM mart_attribution_rules r
JOIN mk USING (channel)
JOIN int_shapley s USING (channel)
JOIN int_markov_removal m USING (channel)
ORDER BY conv_markov DESC;

-- % change of each model vs last-touch (the GA default many teams budget on)
CREATE OR REPLACE TABLE mart_attribution_vs_last_touch AS
SELECT channel,
       round(100 * (conv_first_touch    / conv_last_touch - 1), 1) AS first_touch_pct,
       round(100 * (conv_linear         / conv_last_touch - 1), 1) AS linear_pct,
       round(100 * (conv_time_decay     / conv_last_touch - 1), 1) AS time_decay_pct,
       round(100 * (conv_position_based / conv_last_touch - 1), 1) AS position_based_pct,
       round(100 * (conv_markov         / conv_last_touch - 1), 1) AS markov_pct,
       round(100 * (conv_shapley        / conv_last_touch - 1), 1) AS shapley_pct
FROM mart_attribution_all ORDER BY conv_last_touch DESC;

-- Assist ratio: how often a channel appears in a converting path WITHOUT being last
CREATE OR REPLACE TABLE mart_assist_ratio AS
WITH c AS (
    SELECT t.channel, t.journey_id, max((t.pos = t.path_len)::INT) AS is_last
    FROM int_touchpoints t JOIN int_journeys j USING (journey_id)
    WHERE j.converted GROUP BY ALL
)
SELECT channel,
       sum(is_last)                               AS last_touch_conversions,
       sum(1 - is_last)                           AS assisted_conversions,
       round(sum(1 - is_last)::DOUBLE / nullif(sum(is_last), 0), 3) AS assist_to_last_ratio
FROM c GROUP BY channel ORDER BY assist_to_last_ratio DESC;
