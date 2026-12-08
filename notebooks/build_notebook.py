"""Generates notebooks/grito_attribution_analysis.ipynb (then executed with nbconvert)."""
import nbformat as nbf
nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s))

md("""# Multi-Channel Marketing Analytics & Attribution Framework
**Grito Lab corporate project | Techfest IIT Bombay 2026 | B Nikitha (B.Tech CSE, VIT Vellore)**

This notebook is the analysis layer on top of the SQL marts in `../sql/`. It covers:

1. Data model and data-quality checks
2. Channel performance and acquisition trends
3. Customer journeys and conversion paths
4. Seven attribution models side by side (first, last, linear, time-decay, position-based, **Markov chain**, **Shapley value**)
5. Paid-channel ROI (ROAS, CPA, CAC, break-even CPC) under a transparent cost scenario
6. Customer lifetime value by acquisition channel
7. Campaign efficiency on real cost and click logs (CTR, CPC, CPA, ROAS index), with top and bottom campaigns
8. Budget reallocation with projected impact and sensitivity

**Data (both real, public):**
* **A. Google Analytics 360 sample, Google Merchandise Store**: 401,589 sessions, 1 May to 15 Oct 2018 (Kaggle *Google Analytics Customer Revenue Prediction*, `test_v2`). Real, obfuscated web-analytics data with channel, campaign, and revenue, but **no cost data**.
* **B. Criteo Attribution Modeling for Bidding dataset**: 16.5M display impressions, 675 campaigns, 30 days, CC BY-NC-SA 4.0. Real impression, click, cost and conversion logs. Cost is a transformed unit, not real currency.

> Anything that is **assumed** rather than measured (cost per click, gross margin, response curve) is labelled ASSUMPTION and lives in one SQL table, so it can be changed and re-run.""")

code("""import sys, pathlib, duckdb, pandas as pd, numpy as np, matplotlib.pyplot as plt, matplotlib.ticker as mtick
ROOT = pathlib.Path.cwd().parent if pathlib.Path.cwd().name == 'notebooks' else pathlib.Path.cwd()
sys.path.insert(0, str(ROOT / 'src'))
pd.set_option('display.max_columns', 30); pd.set_option('display.width', 200)
pd.set_option('display.float_format', lambda v: f'{v:,.2f}')

# Rebuild every mart from the SQL files (idempotent, about 10 s)
import runpy; runpy.run_path(str(ROOT / 'src' / 'run_pipeline.py'))
con = duckdb.connect(str(ROOT / 'data' / 'grito.duckdb'), read_only=True)
q = lambda s: con.sql(s).df()
CH = ROOT / 'outputs' / 'charts'; CH.mkdir(parents=True, exist_ok=True)
PAL = {'Referral':'#0F766E','Organic Search':'#2563EB','Direct':'#64748B','Paid Search':'#F59E0B',
       'Display':'#DB2777','Social':'#7C3AED','Affiliates':'#EA580C','Other':'#CBD5E1'}
plt.rcParams.update({'font.family':'DejaVu Sans','axes.spines.top':False,'axes.spines.right':False,
                     'axes.titleweight':'bold','axes.titlesize':12,'figure.dpi':110})
def save(fig, name): fig.tight_layout(); fig.savefig(CH / f'{name}.png', dpi=160, bbox_inches='tight'); plt.show()""")

md("## 1. Data model and quality checks\n`stg_sessions` (1 row per GA session) → `int_touchpoints` → `int_journeys` → `mart_*`. Criteo: `stg_impressions` → `mart_campaigns_criteo` → `mart_campaign_ranking`. Full lineage is in `docs/data_model.md`.")
code("""summary = q('''SELECT count(*) sessions, count(DISTINCT user_id) users, sum(is_conversion::INT) conversions,
       round(sum(revenue_usd),2) revenue_usd, round(100.0*sum(is_conversion::INT)/count(*),3) cr_pct,
       round(sum(revenue_usd)/sum(is_conversion::INT),2) revenue_per_conversion,
       min(session_date) first_day, max(session_date) last_day FROM stg_sessions''')
display(summary)
print('Duplicate session keys removed:', 401589 - int(summary.sessions[0]))
display(q('SELECT * FROM qa_zero_revenue_transactions'))
display(q('SELECT * FROM qa_referral_masked_source'))
display(q('SELECT * FROM qa_attribution_weights'))""")
md("""**Data-quality decisions**
* **Zero-revenue transactions.** 1,700 sessions record a transaction but no revenue, and 96% of them are Direct. They are excluded from the conversion definition (transactions > 0 **and** revenue > 0), so CR, AOV and ROAS stay consistent. Without this step, Direct's conversion rate would be inflated about 3.5x.
* **Masked referral source.** 35,210 sessions that GA labels *Referral* have their source masked to `(direct)` in the public export, and they carry most of Referral's revenue. We keep GA's channel label but treat Referral's lead as a finding to validate (see caveats).
* The attribution weights QA confirms every model hands out exactly one conversion per converting journey.""")

md("## 2. Channel performance and acquisition trends")
code("""kpi = q('SELECT * FROM mart_channel_kpis WHERE channel <> \\'Other\\'')
display(kpi)
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
x = np.arange(len(kpi)); w = .38
ax[0].bar(x-w/2, kpi.session_share_pct, w, label='% of sessions', color='#CBD5E1')
ax[0].bar(x+w/2, kpi.revenue_share_pct, w, label='% of revenue', color=[PAL[c] for c in kpi.channel])
ax[0].set_xticks(x, kpi.channel, rotation=30, ha='right'); ax[0].yaxis.set_major_formatter(mtick.PercentFormatter())
ax[0].set_title('Traffic share vs revenue share'); ax[0].legend(frameon=False)
ax[1].barh(kpi.channel[::-1], kpi.revenue_per_session[::-1], color=[PAL[c] for c in kpi.channel[::-1]])
for i, v in enumerate(kpi.revenue_per_session[::-1]): ax[1].text(v, i, f' ${v:.2f}', va='center', fontsize=9)
ax[1].set_title('Revenue per session (USD)')
save(fig, '01_channel_share')""")
code("""m = q('SELECT * FROM mart_channel_monthly WHERE channel <> \\'Other\\'')
m['month'] = pd.to_datetime(m.month)
rev = m.pivot(index='month', columns='channel', values='revenue_usd').fillna(0)
ses = m.pivot(index='month', columns='channel', values='sessions').fillna(0)
fig, ax = plt.subplots(1, 2, figsize=(12, 4))
ses.plot(ax=ax[0], color=[PAL[c] for c in ses.columns], lw=2, legend=False); ax[0].set_title('Sessions by month')
rev.plot.bar(ax=ax[1], stacked=True, color=[PAL[c] for c in rev.columns], width=.8); ax[1].set_title('Revenue by month (USD)')
ax[1].set_xticklabels([d.strftime('%b') for d in rev.index], rotation=0); ax[1].legend(fontsize=8, frameon=False, ncol=2)
ax[0].set_xlabel(''); ax[1].set_xlabel('')
save(fig, '02_monthly_trend')
print('October covers 1-15 Oct only (partial month).')
display(q('SELECT * FROM mart_channel_device WHERE sessions >= 500 ORDER BY channel, device'))""")
md("""**Reading the channel view**
* **Referral** brings about 15% of sessions but about 44% of revenue, with the highest revenue per session and the lowest bounce rate. It is the highest-intent traffic.
* **Organic Search** is the volume engine (about half of all sessions) and the second-largest revenue source, at a modest conversion rate.
* **Social** (mostly YouTube referrals) and **Affiliates** (the *Data Share Promo* campaign) bring about 12% of sessions but almost no revenue, so their traffic quality is poor.
* **Paid Search** converts better than Organic per session; Display converts worse than Organic per session.""")

md("## 3. Customer journeys and conversion paths\nA journey is a user's sessions up to and including a converting session, within a 30-day lookback. Sessions after the last purchase form a non-converting journey.")
code("""j = q('''SELECT count(*) journeys, sum(converted::INT) converting,
          sum((converted AND path_len>1)::INT) multi_touch, sum((converted AND len(channel_set)>1)::INT) multi_channel FROM int_journeys''')
display(j)
print(f"{100*j.multi_touch[0]/j.converting[0]:.1f}% of conversions need more than one session; "
      f"{100*j.multi_channel[0]/j.converting[0]:.1f}% involve more than one channel.")
pl = q('SELECT * FROM mart_path_length'); ttc = q('SELECT * FROM mart_time_to_convert')
display(pl); display(ttc)
fig, ax = plt.subplots(1, 2, figsize=(12, 4))
ax[0].bar(pl.path_len_bucket, pl.journey_cr_pct, color='#0F766E')
for i, v in enumerate(pl.journey_cr_pct): ax[0].text(i, v, f'{v:.1f}%', ha='center', va='bottom', fontsize=9)
ax[0].set_title('Journey conversion rate by number of sessions'); ax[0].set_xlabel('sessions in journey'); ax[0].yaxis.set_major_formatter(mtick.PercentFormatter())
lab = [b.split(' ', 1)[1] for b in ttc.bucket]
ax[1].barh(lab[::-1], ttc.share_pct[::-1], color='#2563EB'); ax[1].set_title('When do conversions happen? (% of conversions)')
for i, v in enumerate(ttc.share_pct[::-1]): ax[1].text(v, i, f' {v:.1f}%', va='center', fontsize=9)
save(fig, '03_journeys')""")
code("""display(q('SELECT * FROM mart_top_paths LIMIT 12'))
display(q('SELECT * FROM mart_top_multitouch_paths'))
display(q('SELECT * FROM mart_assist_ratio'))""")
md("""**Journey insights**
* Half of all conversions happen in a single session, but conversion rate climbs steeply with engagement, from about 0.9% for one-session journeys to more than 6% at four or more sessions. **Re-engagement (remarketing, email capture, wish-lists) is the strongest lever.**
* Journeys are mostly *single-channel*: users come back the same way (Referral > Referral, Organic > Organic). Cross-channel paths are a small minority, which is why the rule-based models disagree only modestly.
* **Display** has the highest assist ratio (0.57 assists per last-touch conversion): it works more as an introducer than a closer, so last-touch reporting undervalues it.""")

md("""## 4. Attribution models side by side
| Model | Logic | Bias |
|---|---|---|
| First-touch | 100% to the first touch | Over-credits discovery |
| Last-touch | 100% to the converting session | Over-credits closers; GA default |
| Linear | Equal split | Ignores timing |
| Time-decay | Weight 2^(-days before conversion / 7) | Favours recent touches |
| Position-based | 40% first, 40% last, 20% middle | Fixed heuristic |
| **Markov chain** | Removal effect: drop in P(conversion) when a channel is removed from the transition graph, applied path by path | Data-driven; can under-credit low-volume channels |
| **Shapley value** | Average marginal contribution of a channel across all channel coalitions (exact, 2^7 subsets) | Data-driven; ignores order |""")
code("""att = q('SELECT * FROM mart_attribution_all')
models = ['last_touch','first_touch','linear','time_decay','position_based','markov','shapley']
conv = att.set_index('channel')[[f'conv_{m}' for m in models]]; conv.columns = models
display(conv.round(1))
display(q('SELECT * FROM mart_attribution_vs_last_touch'))
fig, ax = plt.subplots(figsize=(12, 4.6))
sub = conv.loc[['Paid Search','Display','Social','Affiliates']]
sub.plot.bar(ax=ax, width=.82, color=['#0F172A','#334155','#64748B','#94A3B8','#CBD5E1','#0F766E','#F59E0B'])
ax.set_title('Attributed conversions for the smaller channels under 7 models'); ax.set_xticklabels(sub.index, rotation=0)
ax.legend(ncol=7, fontsize=8, frameon=False, loc='upper right'); ax.set_xlabel('')
save(fig, '04_attribution_small_channels')
share = conv.div(conv.sum()) * 100
fig, ax = plt.subplots(figsize=(9, 4.2))
im = ax.imshow(share.values, cmap='Greens', aspect='auto')
ax.set_xticks(range(len(models)), models, rotation=30, ha='right'); ax.set_yticks(range(len(share)), share.index)
for i in range(share.shape[0]):
    for k in range(share.shape[1]): ax.text(k, i, f'{share.values[i,k]:.1f}%', ha='center', va='center', fontsize=8,
                                           color='white' if share.values[i,k] > 25 else 'black')
ax.set_title('Share of conversions by channel and model'); save(fig, '05_attribution_heatmap')""")
code("""from attribution import markov_attribution
tr = q('SELECT * FROM int_markov_transitions')
tot = q('SELECT sum(converted::INT) c, sum(revenue_usd) r FROM int_journeys')
mk = markov_attribution(tr, tot.c[0], tot.r[0])
print('Baseline P(conversion | journey start) =', round(mk.attrs['base_conversion_probability'], 5))
display(mk[['channel','p_conv_without','removal_effect']])""")
md("""**What the models tell us**
* The big three (Referral, Organic Search, Direct) are stable under every model, so budget decisions about them do not depend on the attribution choice.
* **Direct gains 7-22% over last-touch** in every multi-touch model. Users who first arrive Direct (returning or brand-aware visitors) often close later through another channel.
* **Paid Search and Display are model-sensitive.** Shapley gives Display +7% over last-touch thanks to its introducer role, while path-level Markov gives it -34%, because in the mixed paths it shares credit with high-volume Referral and Organic Search. We therefore report paid-channel ROI as a **range across models**, not a single number.
* Recommended reporting standard: **Shapley for budgeting** (stable, order-agnostic, sums exactly to total conversions) with **Markov as a challenger** and **last-touch for platform reconciliation**.""")

md("""## 5. Paid-channel ROI (ROAS, CPA, CAC, break-even CPC)
GA has no cost data. **Spend is derived** as paid sessions × assumed CPC (1 paid session ≈ 1 click). The assumptions and their sources are in `dim_cost_assumptions`. Affiliates are costed as a commission on last-click revenue, so their ROAS is close to 1/commission by construction.""")
code("""display(q('SELECT channel, cost_model, unit_cost_low, unit_cost_base, unit_cost_high, source FROM dim_cost_assumptions'))
display(q('SELECT * FROM mart_channel_spend'))
roi = q('SELECT * FROM mart_paid_roi')
display(roi.pivot(index='model', columns='channel', values='roas'))
display(roi.pivot(index='model', columns='channel', values='cpa_usd'))
display(roi.pivot(index='model', columns='channel', values='cac_usd'))
be = q('SELECT * FROM mart_break_even_cpc'); display(be)
display(q('SELECT * FROM mart_roas_sensitivity'))
r2 = roi[roi.channel.isin(['Paid Search','Display'])].pivot(index='model', columns='channel', values='roas').loc[models]
fig, ax = plt.subplots(figsize=(11, 4))
r2.plot.bar(ax=ax, color=[PAL['Display'], PAL['Paid Search']], width=.75)
ax.axhline(1, color='#B91C1C', ls='--', lw=1); ax.text(-0.45, 1.03, 'break-even ROAS = 1', color='#B91C1C', fontsize=8, ha='left')
ax.set_ylim(0, 1.9); ax.legend(ncol=2, frameon=False, loc='upper center')
ax.set_title('ROAS by attribution model (base CPC assumption)'); ax.set_xticklabels(models, rotation=0); ax.set_xlabel('')
save(fig, '06_paid_roas_by_model')""")
md("""**ROI interpretation**
* At the base CPC ($1.31), **Paid Search does not pay back under any model** (ROAS 0.70 to 0.95). Its break-even CPC is only about $0.92 to $1.25 per click, so the problem is spend allocation inside the channel, not the channel itself (see section 8).
* **Display** clears ROAS 1 under every model (1.05 to 1.53) at a $0.55 CPC-equivalent, but it falls below break-even if CPCs approach the $2.64 WordStream display benchmark.
* CAC (spend per *new* customer) is about $104-130 for Paid Search and $91-147 for Display, above the 12-month CLV of customers those channels acquire (section 6), which is another signal to tighten targeting.""")

md("## 6. Customer lifetime value by acquisition channel\nAcquisition channel = the channel of a customer's first observed session. CLV (12 months, gross-margin basis) = AOV × expected 12-month orders × 40% margin (ASSUMPTION).")
code("""clv = q('SELECT * FROM mart_clv_by_channel'); display(clv)
display(q('SELECT * FROM mart_new_vs_repeat'))
fig, ax = plt.subplots(figsize=(10, 4))
c2 = clv[clv.customers >= 20]
ax.bar(c2.acquisition_channel, c2.clv_12m_margin_usd, color=[PAL[c] for c in c2.acquisition_channel])
for i, (v, n) in enumerate(zip(c2.clv_12m_margin_usd, c2.customers)): ax.text(i, v, f'${v:.0f}\\n(n={n})', ha='center', va='bottom', fontsize=9)
ax.set_title('12-month CLV (gross margin, USD) by acquisition channel'); ax.set_ylim(0, c2.clv_12m_margin_usd.max()*1.25)
save(fig, '07_clv')""")
md("""* **Direct-acquired customers are the most valuable** (highest AOV and highest expected repeat orders), followed by Referral.
* **Paid Search customers are worth about $57 in 12-month margin**, about half of the $104-130 Paid Search CAC, so paid acquisition is value-destroying unless CPCs fall or targeting improves.
* The repeat-purchase rate is low for every major channel (about 5-10% of customers buy again in the window), which supports investing in retention (email and loyalty) over pure acquisition.""")

md("""## 7. Campaign efficiency on real cost logs (Criteo display, 675 campaigns)
KPIs: CTR, CPC, CPM, CVR, CPA (= CAC proxy), value (sum of CPO of attributed orders) and ROAS index = value / cost. Campaigns with fewer than 1,000 clicks are excluded from the rankings (579 remain). Composite efficiency score = 40% ROAS percentile + 30% CPA percentile + 20% value-contribution percentile + 10% CTR percentile.
> CTR is about 36% because Criteo sub-sampled non-clicked impressions. Use it to compare campaigns, not as a real-world CTR.""")
code("""display(q('SELECT * FROM mart_criteo_portfolio'))
rk = q('SELECT * FROM mart_campaign_ranking')
cols = ['campaign_id','impressions','clicks','ctr_pct','cpc','conversions','cvr_pct','cpa','value','roas_index','efficiency_score']
print('TOP 10 campaigns'); display(rk[cols].head(10))
print('BOTTOM 10 campaigns'); display(rk[cols].tail(10).iloc[::-1])
qs = q('SELECT * FROM mart_quintile_summary'); display(qs)
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
sc = ax[0].scatter(rk.cost, rk.roas_index, c=rk.quintile, cmap='RdYlGn_r', s=14, alpha=.75)
ax[0].set_xscale('log'); ax[0].set_yscale('log'); ax[0].set_xlabel('campaign cost (log)'); ax[0].set_ylabel('ROAS index (log)')
ax[0].set_title('579 campaigns: spend vs ROAS index'); fig.colorbar(sc, ax=ax[0], label='quintile (1 = best)')
ax[1].bar(qs.quintile.astype(str), qs.cost_share_pct, color='#CBD5E1', label='% of spend')
ax2 = ax[1].twinx(); ax2.plot(qs.quintile.astype(str), qs.roas_index, 'o-', color='#0F766E', lw=2, label='ROAS index')
ax[1].set_xlabel('efficiency quintile'); ax[1].set_title('Spend share vs ROAS by quintile'); ax[1].yaxis.set_major_formatter(mtick.PercentFormatter())
ax2.spines['top'].set_visible(False); ax2.set_ylabel('ROAS index', color='#0F766E')
save(fig, '08_criteo_campaigns')""")
code("""ga_c = q('SELECT * FROM mart_campaigns_ga'); display(ga_c)
gr = q('SELECT * FROM mart_realloc_ga')
fig, ax = plt.subplots(figsize=(11, 4.6))
colors = {'Scale':'#0F766E','Optimise':'#F59E0B','Cut':'#B91C1C'}
short = {'"google + redesign/Accessories March 17" All Users': 'Accessories Mar-17 (All Users)',
         '"google + redesign/Accessories March 17" All Users Similar Audiences': 'Accessories Mar-17 (Similar Aud.)',
         'Page: contains "/google+redesign/drinkware" Similar Audiences': 'Drinkware page (Similar Aud.)'}
lbl = [short.get(c, c) for c in gr.campaign]
y = np.arange(len(gr))[::-1]
ax.barh(y, gr.roas, color=[colors[a] for a in gr.action]); ax.set_yticks(y, lbl)
ax.axvline(1, color='black', ls='--', lw=.8)
for yi, v, a in zip(y, gr.roas, gr.action): ax.text(v + 0.03, yi, f'{v:.2f}  {a}', va='center', fontsize=8)
ax.set_title('GA paid campaigns: ROAS at base CPC and recommended action'); ax.set_xlim(0, gr.roas.max()*1.3)
save(fig, '09_ga_campaigns')""")
md("""* **Top GA campaigns:** *AW - Office*, *AW - Bags*, *AW - Google Brand* and *AW - Apparel*, with 2.2-3.3% CR and $2.3-3.9 revenue per session.
* **Bottom GA campaigns:** *AW - YouTube Brand* takes about 42% of tagged paid-search spend but returns $0.08 per session (ROAS 0.06). *Run of Network*, *Smart Display* and the *Similar Audiences* lines generated no revenue.
* **Criteo:** the top quintile earns about 3.3x the ROAS index of the bottom quintile at about one-eleventh of its CPA, yet Q4 still takes about 25% of the budget.""")

md("""## 8. Budget reallocation (budget-neutral)
Response curve ASSUMPTION: outcome ∝ spend^β, with β = 0.6 (diminishing returns); sensitivity at β = 0.4 and 0.8.
* **GA paid search:** cut 80% of the spend on campaigns with ROAS < 0.5 (keeping 20% as a learning budget) and move it to the 'Scale' campaigns (ROAS ≥ 1.5 with ≥ 10 conversions) in proportion to their spend. Campaigns with high ROAS on fewer than 10 conversions stay at current spend for testing.
* **Criteo display:** cut the bottom quintile by 50% and Q4 by 25%, and move that budget to Q1-Q2 in proportion to their spend.""")
code("""gs = q('SELECT * FROM mart_realloc_ga_summary'); display(gs)
display(gr[['campaign','spend','new_spend','revenue_usd','projected_revenue','action']])
cs = q('SELECT * FROM mart_realloc_criteo'); display(cs)
fig, ax = plt.subplots(1, 2, figsize=(12, 3.8))
for a, df, col, ttl in [(ax[0], gs, 'revenue_uplift_pct', 'GA paid search: revenue uplift'),
                        (ax[1], cs, 'conversions_uplift_pct', 'Criteo display: conversion uplift')]:
    a.bar(df.beta.astype(str), df[col], color=['#94A3B8','#0F766E','#94A3B8'])
    for i, v in enumerate(df[col]): a.text(i, v, f'+{v:.1f}%', ha='center', va='bottom', fontsize=10, fontweight='bold')
    a.set_xlabel('response elasticity β (0.6 = base case)'); a.set_title(ttl + ' at flat budget'); a.set_ylim(0, df[col].max()*1.25)
save(fig, '10_reallocation')""")
md("""### Recommendations
1. **Fix paid search before scaling it.** Move about 43% of paid-search spend out of *AW - YouTube Brand*, *Run of Network*, *Smart Display* and the *Similar Audiences* lines into *Office*, *Bags*, *Google Brand* and *Apparel*. Projected: +46% paid-search revenue at flat spend (range +29% to +67%), with ROAS rising from 0.96 to 1.40.
2. **Display: rebalance by efficiency quintile.** Moving 11.2% of display budget from the bottom two quintiles to the top two projects +8.9% conversions (range +5.7% to +12.3%) and +4.8% value at the same cost.
3. **Protect and grow Referral and Organic.** Together they produce about 73% of revenue at no media cost. Fund partner and referral programmes and SEO content for the categories that convert in paid search (Office, Bags, Apparel).
4. **Re-engagement over acquisition.** Conversion rate rises from about 0.9% to more than 6% once a journey reaches four or more sessions, and repeat rates are low, so invest in remarketing lists, email capture and post-purchase flows.
5. **Social and Affiliates: stop buying volume.** Together they bring about 12% of sessions but 0.3% of revenue. Re-brief the *Data Share Promo* affiliates on intent, and use YouTube for awareness measured by assisted conversions, not ROAS.
6. **Measurement:** adopt Shapley for budget decisions, track Markov as a challenger, add cost import (Google Ads to GA) so ROAS stops depending on benchmarks, and validate attribution with geo or holdout lift tests.""")

md("## Headline numbers used in the deck, dashboard and README\nPrinted here so that every figure in the deliverables can be traced to a notebook output (see `docs/qa_number_check.md`).")
code("""k = q('SELECT * FROM mart_channel_kpis').set_index('channel')
raw_rows = q('SELECT count(*) n FROM raw_ga_full').n[0]
zr = q('SELECT * FROM qa_zero_revenue_transactions').set_index('channel').sessions_with_txn_but_no_revenue
gr2 = q('SELECT * FROM mart_realloc_ga'); sc = gr2[gr2.action == 'Scale']
qs2 = q('SELECT * FROM mart_quintile_summary').set_index('quintile')
rk2 = q('SELECT * FROM mart_campaign_ranking')
yt = gr2[gr2.campaign == 'AW - YouTube Brand'].iloc[0]
H = {
 'raw GA rows': f"{raw_rows:,}",
 'sessions after de-duplication': f"{int(summary.sessions[0]):,}",
 'zero-revenue transaction sessions (total / Direct / % Direct)': f"{int(zr.sum()):,} / {int(zr['Direct']):,} / {100*zr['Direct']/zr.sum():.1f}%",
 'Referral + Organic revenue share %': f"{k.loc['Referral','revenue_share_pct'] + k.loc['Organic Search','revenue_share_pct']:.1f}",
 'Social + Affiliates session share % / revenue share %': f"{k.loc['Social','session_share_pct'] + k.loc['Affiliates','session_share_pct']:.1f} / {k.loc['Social','revenue_share_pct'] + k.loc['Affiliates','revenue_share_pct']:.2f}",
 'Scale campaigns ROAS range': f"{sc.roas.min():.2f} - {sc.roas.max():.2f}",
 'Scale campaigns CR range %': f"{ga_c[ga_c.campaign.isin(sc.campaign)].cr_pct.min():.2f} - {ga_c[ga_c.campaign.isin(sc.campaign)].cr_pct.max():.2f}",
 'AW - YouTube Brand share of tagged paid-search spend %': f"{100*yt.spend/gr2[gr2.channel=='Paid Search'].spend.sum():.1f}",
 'Criteo campaigns ranked (>= 1,000 clicks)': f"{len(rk2):,}",
 'Criteo quintile CPA Q1..Q5': ', '.join(f"{v:.4f}" for v in qs2.cpa),
 'Criteo Q1/Q5 ROAS-index ratio, Q5/Q1 CPA ratio': f"{qs2.loc[1,'roas_index']/qs2.loc[5,'roas_index']:.2f}x, {qs2.loc[5,'cpa']/qs2.loc[1,'cpa']:.1f}x",
 'Criteo top / bottom campaign (ROAS idx, CPA)': f"{rk2.iloc[0].campaign_id} ({rk2.iloc[0].roas_index:.2f}, {rk2.iloc[0].cpa:.4f}) / {rk2.iloc[-1].campaign_id} ({rk2.iloc[-1].roas_index:.2f}, {rk2.iloc[-1].cpa:.4f})",
 'Journey CR 4 sessions / 1 session': f"{pl.set_index('path_len_bucket').loc['4','journey_cr_pct']/pl.set_index('path_len_bucket').loc['1','journey_cr_pct']:.1f}x",
 'Paid-search cut rule: share of spend removed from Cut campaigns %': '80',
}
for kk, vv in H.items(): print(f'{kk:70s} {vv}')
display(att.set_index('channel')[[c for c in att.columns if c.startswith('conv_')]].div(att[[c for c in att.columns if c.startswith('conv_')]].sum().values).mul(100).round(1))""")
md("""## 9. Assumptions and caveats
* **Cost:** GA spend is *derived* from benchmark CPCs (2016-2026 sources) applied to 2018 traffic. Rankings *within* a channel do not depend on CPC; absolute ROAS does (see sensitivity).
* **Criteo** cost and CPO are transformed units, CTR is inflated by sub-sampling, and it is a single display network, so it is used for campaign-efficiency mechanics, not merged with GA dollars.
* **Cookies:** GA journeys are per cookie (`fullVisitorId`), so cross-device journeys look like separate users and multi-touch paths are under-counted.
* **Obfuscation:** the public GA export masks some sources (the Referral `(direct)` sessions) and has 1,700 zero-revenue transactions.
* **Attribution is correlational.** Markov and Shapley measure contribution within observed paths, not causal lift. Confirm with experiments before large shifts.
* **CLV** uses a 40% gross-margin ASSUMPTION and a 168-day observation window annualised.""")
nb.cells = C
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
nbf.write(nb, 'notebooks/grito_attribution_analysis.ipynb')
print('notebook written')
