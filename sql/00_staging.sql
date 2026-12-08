-- =====================================================================
-- 00_staging.sql  |  Data model: typed, cleaned staging tables
-- Source A: Google Analytics 360 sample (Google Merchandise Store),
--           Kaggle "GA Customer Revenue Prediction" test_v2 extract
--           (401,589 sessions, 2018-05-01 .. 2018-10-15)
-- Source B: Criteo Attribution Modeling for Bidding dataset (30 days,
--           16.5M display impressions, 675 campaigns), CC BY-NC-SA 4.0
-- raw_ga_full and raw_criteo are loaded by src/load_raw.py
-- =====================================================================

-- ---------- A. one row per GA session ----------
CREATE OR REPLACE TABLE stg_sessions AS
SELECT
    fullVisitorId                                             AS user_id,
    fullVisitorId || '_' || visitId                           AS session_id,
    CAST(visitNumber AS INTEGER)                              AS visit_number,
    make_timestamp(CAST(visitStartTime AS BIGINT) * 1000000)   AS session_ts,   -- UTC
    strptime(date, '%Y%m%d')::DATE                            AS session_date,
    CASE WHEN channelGrouping = '(Other)' THEN 'Other'
         ELSE channelGrouping END                             AS channel,
    json_extract_string(trafficSource, '$.source')            AS source,
    json_extract_string(trafficSource, '$.medium')            AS medium,
    json_extract_string(trafficSource, '$.campaign')          AS campaign,
    json_extract_string(trafficSource, '$.adwordsClickInfo.adNetworkType') AS ad_network,
    json_extract_string(device, '$.deviceCategory')           AS device,
    json_extract_string(geoNetwork, '$.country')              AS country,
    COALESCE(TRY_CAST(json_extract_string(totals, '$.pageviews')  AS INTEGER), 0) AS pageviews,
    COALESCE(TRY_CAST(json_extract_string(totals, '$.timeOnSite') AS INTEGER), 0) AS time_on_site_s,
    COALESCE(TRY_CAST(json_extract_string(totals, '$.bounces')    AS INTEGER), 0) AS bounce,
    COALESCE(TRY_CAST(json_extract_string(totals, '$.newVisits')  AS INTEGER), 0) AS new_visit,
    COALESCE(TRY_CAST(json_extract_string(totals, '$.transactions') AS INTEGER), 0) AS transactions,
    -- GA stores revenue in micro-units (USD x 10^6); transactionRevenue excludes tax/shipping
    COALESCE(TRY_CAST(json_extract_string(totals, '$.transactionRevenue') AS DOUBLE), 0) / 1e6 AS revenue_usd
FROM raw_ga_full;

-- de-duplicate (the export contains a handful of duplicate session keys)
CREATE OR REPLACE TABLE stg_sessions AS
SELECT * EXCLUDE (rn) FROM (
    SELECT *, row_number() OVER (PARTITION BY session_id ORDER BY session_ts) AS rn
    FROM stg_sessions) WHERE rn = 1;

-- Conversion definition: a session with >= 1 transaction AND recorded revenue > 0.
-- 1,700 sessions carry transactions but no revenue (96% of them Direct); they are
-- excluded from conversion/revenue KPIs and reported in qa_zero_revenue_transactions.
ALTER TABLE stg_sessions ADD COLUMN is_conversion BOOLEAN;
UPDATE stg_sessions SET is_conversion = (transactions > 0 AND revenue_usd > 0);

CREATE OR REPLACE TABLE qa_zero_revenue_transactions AS
SELECT channel, count(*) AS sessions_with_txn_but_no_revenue
FROM stg_sessions WHERE transactions > 0 AND revenue_usd = 0
GROUP BY channel ORDER BY 2 DESC;

-- ---------- B. one row per Criteo display impression ----------
CREATE OR REPLACE VIEW stg_impressions AS
SELECT
    timestamp                       AS ts_s,            -- seconds since dataset start
    uid                             AS user_id,
    CAST(campaign AS VARCHAR)       AS campaign_id,
    click::BOOLEAN                  AS is_click,
    conversion::BOOLEAN             AS led_to_conversion, -- any conversion within 30d of impression
    CASE WHEN conversion_id = -1 THEN NULL ELSE conversion_id END AS conversion_id,
    attribution::BOOLEAN            AS conversion_attributed, -- advertiser credited the display channel
    cost                            AS cost,           -- transformed currency units (not real money)
    cpo                             AS cpo             -- value the advertiser pays per attributed order
FROM raw_criteo;

-- QA: GA labels 35k sessions 'Referral' although source/medium were masked to
-- (direct)/(none) in the public export (likely an obfuscated internal referrer).
CREATE OR REPLACE TABLE qa_referral_masked_source AS
SELECT (source = '(direct)') AS source_masked,
       count(*) AS sessions, sum(is_conversion::INT) AS conversions, round(sum(revenue_usd), 2) AS revenue_usd
FROM stg_sessions WHERE channel = 'Referral' GROUP BY 1 ORDER BY 1;
