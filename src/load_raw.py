"""Load raw source files into DuckDB (data/grito.duckdb). Run once after scripts/download_data.sh."""
import duckdb, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
con = duckdb.connect(str(ROOT / "data" / "grito.duckdb"))
con.sql(f"""CREATE OR REPLACE TABLE raw_ga_full AS
SELECT channelGrouping, date, device, fullVisitorId, geoNetwork, totals, trafficSource,
       visitId, visitNumber, visitStartTime
FROM read_csv('{ROOT}/data/raw/ga_sessions_full.csv', header=true, all_varchar=true, max_line_size=100000000)""")
con.sql(f"""CREATE OR REPLACE TABLE raw_criteo AS
SELECT timestamp, uid, campaign, conversion, conversion_timestamp, conversion_id, attribution,
       click, click_pos, click_nb, cost, cpo, time_since_last_click
FROM read_csv('{ROOT}/data/raw/criteo_attribution_dataset.tsv.gz', delim='\t', header=true)""")
print(con.sql("SELECT 'ga' src, count(*) n FROM raw_ga_full UNION ALL SELECT 'criteo', count(*) FROM raw_criteo"))
