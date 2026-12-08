-- =====================================================================
-- 04_markov_inputs.sql | Inputs for data-driven models (Markov, Shapley)
-- Markov: first-order transition counts between states
--   (start) -> channel_1 -> ... -> channel_n -> (conversion | null)
-- Shapley: conversions and journeys per unique channel set (coalition)
-- =====================================================================
CREATE OR REPLACE TABLE int_markov_transitions AS
WITH steps AS (
    SELECT journey_id, pos, path_len, channel, converted
    FROM int_touchpoints t JOIN (SELECT journey_id, converted FROM int_journeys) j USING (journey_id)
), edges AS (
    SELECT '(start)' AS from_state, channel AS to_state FROM steps WHERE pos = 1
    UNION ALL
    SELECT a.channel, b.channel
    FROM steps a JOIN steps b ON a.journey_id = b.journey_id AND b.pos = a.pos + 1
    UNION ALL
    SELECT channel, CASE WHEN converted THEN '(conversion)' ELSE '(null)' END
    FROM steps WHERE pos = path_len
)
SELECT from_state, to_state, count(*) AS n
FROM edges GROUP BY ALL ORDER BY from_state, n DESC;

CREATE OR REPLACE TABLE int_channel_sets AS
SELECT array_to_string(channel_set, '|') AS channel_set,
       len(channel_set)                  AS n_channels,
       count(*)                          AS journeys,
       sum(converted::INT)               AS conversions,
       round(sum(revenue_usd), 2)        AS revenue_usd
FROM int_journeys
GROUP BY 1, 2
ORDER BY conversions DESC;
