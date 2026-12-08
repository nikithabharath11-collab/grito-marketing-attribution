# Multi-Channel Marketing Analytics & Attribution Framework

**Grito Lab corporate project · Techfest IIT Bombay 2026**
Built by **B Nikitha**, B.Tech CSE, VIT Vellore

**Live dashboard:** https://nikithabharath11-collab.github.io/grito-marketing-attribution/
**Notebook:** [`notebooks/grito_attribution_analysis.ipynb`](notebooks/grito_attribution_analysis.ipynb) (executed, with outputs)
**Findings deck (PDF, 14 slides):** [`deck/Grito_Labs_Multi-Channel_Attribution_Findings_B_Nikitha.pdf`](deck/Grito_Labs_Multi-Channel_Attribution_Findings_B_Nikitha.pdf) · [Google Drive copy](https://drive.google.com/file/d/1VjezuoGzPGEUdRxCo6TIAI1Swx2sS1Jz/view)

An end-to-end, SQL-first framework that answers four questions: which channels and campaigns really drive revenue, how much credit each touchpoint deserves, what paid media returns, and where the next dollar should go.

| Scope item in the brief | Where it is answered |
|---|---|
| Channel-level performance and ROI | `sql/01_channel_performance.sql`, `sql/08_spend_roi.sql`, notebook §2 and §5 |
| Customer journeys and high-impact conversion paths | `sql/02_journeys.sql`, notebook §3 |
| Attribution models (7, side by side) | `sql/03_attribution_rules.sql`, `sql/04*`, `src/attribution.py`, notebook §4 |
| KPIs: CR, ROAS, CAC, CTR, CPC, CLV | `sql/01`, `06`, `07`, `08`; KPI dictionary in [`docs/data_model.md`](docs/data_model.md) |
| High- and under-performing campaigns | `sql/05_campaigns_ga.sql`, `sql/06_campaigns_criteo.sql`, notebook §7 |
| Budget reallocation with quantitative rationale | `sql/09_budget_reallocation.sql`, notebook §8 |
| Data model, methodology and assumptions | [`docs/data_model.md`](docs/data_model.md), [`docs/methodology.md`](docs/methodology.md) |

## Data (real and public; nothing is fabricated)
| | Dataset | Size | Licence / terms |
|---|---|---|---|
| A | **Google Analytics 360 sample, Google Merchandise Store**: Kaggle [*Google Analytics Customer Revenue Prediction*](https://www.kaggle.com/c/ga-customer-revenue-prediction/data) `test_v2.csv`, from Google's BigQuery GA360 sample | 401,589 sessions, 296,530 users, 1 May–15 Oct 2018 | Kaggle competition and Google terms. Raw data is **not** redistributed; download with `scripts/download_data.sh` |
| B | **[Criteo Attribution Modeling for Bidding](https://ailab.criteo.com/criteo-attribution-modeling-bidding-dataset/)** (Diemert, Meynet, Galland & Lefortier, AdKDD 2017) | 16,468,027 impressions, 675 campaigns, 30 days | **CC BY-NC-SA 4.0**. Derived tables in `outputs/` are shared under the same licence |

**What is assumed, not measured** (each one sits in a SQL table with sources and low/high values):
* GA has **no cost data**. Paid spend is *derived* as paid sessions × benchmark CPC (Paid Search $1.31, Display $0.55 CPC-equivalent; Affiliates at a 10% commission).
* Gross margin is 40% (for CLV and margin break-even).
* The response curve is outcome ∝ spend^0.6 (sensitivity 0.4 / 0.8) for the reallocation projections.
* Criteo cost and value are **transformed units** (ratios are comparable, but they are not dollars), and its CTR is inflated by sub-sampling.

## Key findings
1. **Referral + Organic Search = 73.3% of revenue with no media cost.** Referral turns 14.8% of sessions into 43.9% of revenue ($4.12 per session).
2. **Conversion is a re-engagement game.** Journey conversion rate rises from 0.95% (1 session) to 6.73% (4 sessions). 49.4% of conversions need more than one visit, but only 11.2% cross channels.
3. **Attribution choice matters for the small, paid channels.** Across 7 models Referral and Organic move by at most 5.3%, and Direct by up to +21.8%. Display ranges from −34.0% (Markov) to +6.6% (Shapley) vs last-touch, and has the highest assist ratio (0.57).
4. **Paid Search does not pay back at the current mix.** ROAS is 0.70–0.95 across models at a $1.31 CPC; break-even CPC is $0.92 (Markov). CAC of $104–130 is about 2x the $57 12-month margin CLV of the customers it acquires.
5. **One campaign is the leak.** *AW - YouTube Brand* takes 43% of tagged paid-search spend at ROAS 0.06, while *Office, Bags, Google Brand* and *Apparel* return 1.77–2.96.
6. **Display (Criteo, 579 ranked campaigns):** the top quintile earns 3.3x the ROAS index of the bottom at 1/11 of the CPA, yet Q4 still takes 25.1% of spend.

## Recommendations (budget-neutral)
* **Paid search reshuffle:** move 43.2% of spend out of ROAS < 0.5 campaigns into the four *Scale* campaigns. Projected **+46.4% revenue** (range +28.5% to +67.3%), with ROAS rising from 0.96 to 1.40.
* **Display quintile rebalance:** move 11.2% of budget from Q4–Q5 to Q1–Q2. Projected **+8.9% conversions** (range +5.7% to +12.3%) and +4.8% value.
* **Grow Referral and Organic** with partner programmes and SEO for the categories that convert in paid.
* **Invest in re-engagement:** remarketing, email capture and post-purchase flows (repeat rate is under 10%).
* **Stop buying low-intent volume:** Social and Affiliates bring 11.9% of sessions but 0.34% of revenue.
* **Measurement:** use Shapley for budgeting with Markov as a challenger, import real ad cost, and run lift tests before scaling.

## Repository layout
```
sql/                 10 DuckDB SQL files: staging → journeys → attribution → campaigns → CLV → ROI → reallocation
src/attribution.py   Markov removal-effect (absorbing chain) and exact Shapley value
src/run_pipeline.py  runs everything and exports outputs/tables/*.csv and dashboard/data.json
src/build_dashboard.py, src/build_deck.py   dashboard (static HTML + Chart.js) and PDF deck, generated from the same marts
notebooks/           executed analysis notebook with charts (built by notebooks/build_notebook.py)
outputs/tables/      every mart as CSV       outputs/charts/  notebook charts
docs/                data model, KPI dictionary, methodology and assumptions
index.html           GitHub Pages dashboard (copy of dashboard/index.html)
```

## Reproduce
```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
bash scripts/download_data.sh          # about 8.3 GB of public data into data/raw/
python src/load_raw.py                 # load into DuckDB
python src/run_pipeline.py             # SQL marts + Markov/Shapley + exports
python notebooks/build_notebook.py && jupyter nbconvert --to notebook --execute --inplace notebooks/grito_attribution_analysis.ipynb
python src/build_dashboard.py && python src/build_deck.py
```

## Caveats
Cookie-level journeys miss cross-device paths. The public GA export is obfuscated: 35,210 "Referral" sessions show source `(direct)`, and 1,700 transactions have no revenue (excluded). Cost benchmarks from 2016–2026 are applied to 2018 traffic, so absolute ROAS is indicative while rankings are robust. Attribution is correlational, so validate it with experiments.

*Code: MIT licence. Data: see the licences above.*
