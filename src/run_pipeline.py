"""End-to-end pipeline: SQL marts -> data-driven attribution -> ROI & budget marts -> exports.
Usage:  python src/run_pipeline.py        (expects data/grito.duckdb with raw tables; see src/load_raw.py)
"""
import json, pathlib, sys
import duckdb, pandas as pd
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from attribution import markov_attribution, shapley_attribution

con = duckdb.connect(str(ROOT / "data" / "grito.duckdb"))

def run_sql(name):
    con.execute((ROOT / "sql" / name).read_text())
    print("ran", name)

for f in ["00_staging.sql", "01_channel_performance.sql", "02_journeys.sql",
          "03_attribution_rules.sql", "04_markov_inputs.sql", "05_campaigns_ga.sql",
          "06_campaigns_criteo.sql", "07_clv.sql"]:
    run_sql(f)

# ---------- data-driven attribution ----------
tot = con.sql("SELECT sum(converted::INT) c, sum(revenue_usd) r FROM int_journeys").fetchall()[0]
markov = markov_attribution(con.sql("SELECT * FROM int_markov_transitions").df(), tot[0], tot[1])
sets = con.sql("SELECT * FROM int_channel_sets").df()
shap_c = shapley_attribution(sets, "conversions").rename("conv_shapley")
shap_r = shapley_attribution(sets, "revenue_usd").rename("rev_shapley")
con.register("mk_df", markov[["channel", "removal_effect"]])
con.execute("CREATE OR REPLACE TABLE int_markov_removal AS SELECT * FROM mk_df")
sh = pd.concat([shap_c, shap_r], axis=1).rename_axis("channel").reset_index()
con.register("sh_df", sh)
con.execute("CREATE OR REPLACE TABLE int_shapley AS SELECT * FROM sh_df")
run_sql("04b_data_driven_allocation.sql")
print("markov base conversion probability:", markov.attrs["base_conversion_probability"])

for f in ["08_spend_roi.sql", "09_budget_reallocation.sql"]:
    run_sql(f)

# ---------- exports ----------
out = ROOT / "outputs" / "tables"; out.mkdir(parents=True, exist_ok=True)
tables = [r[0] for r in con.sql("SELECT table_name FROM information_schema.tables WHERE table_name LIKE 'mart_%' OR table_name LIKE 'qa_%' OR table_name LIKE 'dim_%' ORDER BY 1").fetchall()]
data = {}
for t in tables:
    df = con.sql(f"SELECT * FROM {t}").df()
    df.to_csv(out / f"{t}.csv", index=False)
    data[t] = json.loads(df.to_json(orient="records", date_format="iso"))
summary = con.sql("""SELECT count(*) sessions, count(DISTINCT user_id) users,
    sum(is_conversion::INT) conversions, round(sum(revenue_usd),2) revenue,
    min(session_date)::VARCHAR start_date, max(session_date)::VARCHAR end_date FROM stg_sessions""").df()
data["summary"] = json.loads(summary.to_json(orient="records"))[0]
data["journeys"] = json.loads(con.sql("""SELECT count(*) journeys, sum(converted::INT) converting,
    sum((converted AND path_len>1)::INT) multi_touch_conv, sum((converted AND len(channel_set)>1)::INT) multi_channel_conv
    FROM int_journeys""").df().to_json(orient="records"))[0]
(ROOT / "dashboard" / "data.json").write_text(json.dumps(data, indent=1))
print("exported", len(tables), "tables")
con.close()
