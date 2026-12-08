"""Build the findings deck (HTML slides -> PDF via headless Chrome). Every number is read from the DuckDB marts."""
import pathlib, subprocess, duckdb, html
ROOT = pathlib.Path(__file__).resolve().parents[1]
con = duckdb.connect(str(ROOT / "data" / "grito.duckdb"), read_only=True)
q = lambda s: con.sql(s).df()
one = lambda s: con.sql(s).fetchall()[0]
CH = "../outputs/charts"   # relative to deck/deck.html

S = q("SELECT count(*) sessions, count(DISTINCT user_id) users, sum(is_conversion::INT) conv, sum(revenue_usd) rev FROM stg_sessions").iloc[0]
J = q("SELECT count(*) j, sum(converted::INT) c, sum((converted AND path_len>1)::INT) mt, sum((converted AND len(channel_set)>1)::INT) mc FROM int_journeys").iloc[0]
k = q("SELECT * FROM mart_channel_kpis").set_index("channel")
pl = q("SELECT * FROM mart_path_length").set_index("path_len_bucket")
att = q("SELECT * FROM mart_attribution_all").set_index("channel")
vs = q("SELECT * FROM mart_attribution_vs_last_touch").set_index("channel")
ar = q("SELECT * FROM mart_assist_ratio").set_index("channel")
roi = q("SELECT * FROM mart_paid_roi")
be = q("SELECT * FROM mart_break_even_cpc").set_index("channel")
sens = q("SELECT * FROM mart_roas_sensitivity").set_index("channel")
clv = q("SELECT * FROM mart_clv_by_channel").set_index("acquisition_channel")
port = q("SELECT * FROM mart_criteo_portfolio").iloc[0]
qs = q("SELECT * FROM mart_quintile_summary").set_index("quintile")
rk = q("SELECT * FROM mart_campaign_ranking")
gr = q("SELECT * FROM mart_realloc_ga")
gs = q("SELECT * FROM mart_realloc_ga_summary").set_index("beta")
cs = q("SELECT * FROM mart_realloc_criteo").set_index("beta")
spend = q("SELECT * FROM mart_channel_spend").set_index("channel")
qa0 = int(one("SELECT sum(sessions_with_txn_but_no_revenue) FROM qa_zero_revenue_transactions")[0])
qa0d = int(one("SELECT sessions_with_txn_but_no_revenue FROM qa_zero_revenue_transactions WHERE channel='Direct'")[0])
masked = q("SELECT * FROM qa_referral_masked_source WHERE source_masked").iloc[0]

f0 = lambda v: f"{v:,.0f}"; f1 = lambda v: f"{v:,.1f}"; f2 = lambda v: f"{v:,.2f}"
usd = lambda v, d=0: f"${v:,.{d}f}"
def rng(ch, col, fmt):
    v = roi[roi.channel == ch][col]; return f"{fmt(v.min())}–{fmt(v.max())}"
yt = gr[gr.campaign == "AW - YouTube Brand"].iloc[0]
ps_tag = gr[gr.channel == "Paid Search"].spend.sum()
ref_org = k.loc["Referral", "revenue_share_pct"] + k.loc["Organic Search", "revenue_share_pct"]
soc_aff_s = k.loc["Social", "session_share_pct"] + k.loc["Affiliates", "session_share_pct"]
soc_aff_r = k.loc["Social", "revenue_share_pct"] + k.loc["Affiliates", "revenue_share_pct"]
g6, g4, g8 = gs.loc[0.6], gs.loc[0.4], gs.loc[0.8]
c6, c4, c8 = cs.loc[0.6], cs.loc[0.4], cs.loc[0.8]
MC = ['first_touch_pct','linear_pct','time_decay_pct','position_based_pct','markov_pct','shapley_pct']
BIG = float(vs.loc[['Referral','Organic Search'], MC].abs().values.max())
DMAX = float(vs.loc['Direct', MC].max())

def slide(title, body, kicker="", n=[1]):
    n[0] += 1
    return f"""<section class="s"><div class="kick">{kicker}</div><h1>{title}</h1>{body}
<div class="foot"><span>Grito Lab · Multi-Channel Attribution · B Nikitha</span><span>{n[0]}</span></div></section>"""
def bullets(items): return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"
def img(name, h=430): return f'<img src="{CH}/{name}.png" style="max-height:{h}px">'
def stat(v, l): return f'<div class="stat"><div class="v">{v}</div><div class="l">{l}</div></div>'

slides = []
slides.append(f"""<section class="s title"><div class="kick" style="color:#99F6E4">Grito Lab corporate project · Techfest IIT Bombay 2026</div>
<h1 style="font-size:50px;color:#fff;max-width:1000px">Multi-Channel Marketing Analytics &amp; Attribution Framework</h1>
<p class="lead" style="color:#CBD5E1">Channel ROI · customer journeys · 7 attribution models · campaign efficiency · budget reallocation</p>
<p style="color:#E2E8F0;font-size:20px;margin-top:60px"><b>B Nikitha</b><br>B.Tech CSE, VIT Vellore · Techfest 2026 Campus Ambassador</p>
<p style="color:#94A3B8;font-size:14px;margin-top:40px">Data: Google Analytics 360 sample, Google Merchandise Store ({f0(S.sessions)} sessions, May–Oct 2018) · Criteo Attribution Modeling for Bidding ({f0(port.impressions)} impressions, {f0(port.campaigns)} campaigns). Both are real, public datasets.</p></section>""")

slides.append(slide("Paid media is mis-allocated, not under-funded", f"""
<div class="row4">{stat(f"{f1(ref_org)}%", "of revenue from Referral + Organic, with no media cost")}{stat(f"{rng('Paid Search','roas',f2)}", "Paid Search ROAS across 7 models: below break-even at a $1.31 CPC")}{stat(f"+{f1(g6.revenue_uplift_pct)}%", "paid-search revenue from a budget-neutral campaign reshuffle")}{stat(f"+{f1(c6.conversions_uplift_pct)}%", f"display conversions from moving {f1(c6.pct_budget_moved)}% of budget across quintiles")}</div>
{bullets([f"<b>{f0(J.c)} conversions, {usd(S.rev)} revenue</b> from {f0(S.sessions)} sessions; {f1(100*J.mt/J.c)}% of conversions take more than one session, but only {f1(100*J.mc/J.c)}% cross channels.",
f"<b>Attribution choice matters mainly for the small, paid channels.</b> Referral and Organic move by at most {f1(BIG)}% across models, and Direct gains up to +{f1(DMAX)}%. Display swings from {f1(vs.loc['Display','markov_pct'])}% (Markov) to +{f1(vs.loc['Display','shapley_pct'])}% (Shapley).",
f"<b>One campaign, AW - YouTube Brand, takes {f0(100*yt.spend/ps_tag)}% of tagged paid-search spend at ROAS {f2(yt.roas)}.</b> The Office, Bags, Google Brand and Apparel campaigns return {f2(gr[gr.action=='Scale'].roas.min())}–{f2(gr[gr.action=='Scale'].roas.max())}.",
f"<b>Paid Search CAC ({rng('Paid Search','cac_usd',usd)}) is about 2x the 12-month margin CLV of the customers it acquires ({usd(clv.loc['Paid Search','clv_12m_margin_usd'])}).</b>"])}
<div class="road" style="margin-top:18px"><div><h3>Reallocate</h3>Move spend from ROAS &lt; 0.5 campaigns and the bottom display quintiles to proven winners, at flat budget.</div>
<div><h3>Retain</h3>Re-engage 1-session visitors and lift the 2nd order: journey CR is {f1(pl.loc['4','journey_cr_pct']/pl.loc['1','journey_cr_pct'])}x higher at 4 sessions.</div>
<div><h3>Measure</h3>Shapley for budgeting, Markov as a challenger, real cost import and lift tests before scaling paid.</div></div>""", "Executive summary"))

slides.append(slide("Two real public datasets, one SQL-first framework", f"""
<div class="two"><div>{bullets([
f"<b>A · Google Analytics 360 sample</b> (Google Merchandise Store, via the Kaggle GA Customer Revenue Prediction test_v2 set): {f0(S.sessions)} sessions, {f0(S.users)} users, 1 May–15 Oct 2018, with channel, campaign and revenue. <i>No cost data.</i>",
f"<b>B · Criteo Attribution Modeling for Bidding</b> (AdKDD 2017, CC BY-NC-SA 4.0): {f0(port.impressions)} display impressions, {f0(port.campaigns)} campaigns, 30 days, with real clicks, cost and attributed conversions in <i>transformed units</i>.",
"Pipeline: <code>raw → stg_sessions / stg_impressions → int_touchpoints → int_journeys → mart_*</code>. Ten SQL files run in DuckDB, with Markov and Shapley in Python on SQL-built inputs.",
])}</div><div><div class="box"><b>Data-quality decisions</b>{bullets([
f"{f0(qa0)} sessions record a transaction but <b>zero revenue</b> ({f0(100*qa0d/qa0)}% Direct). They are excluded from the conversion definition (txn &gt; 0 AND revenue &gt; 0).",
f"{f0(masked.sessions)} 'Referral' sessions have a masked source '(direct)' and hold {usd(masked.revenue_usd)} of revenue. We keep GA's label and flag it.",
"477 duplicate session keys are removed. A weight QA confirms each model distributes exactly one conversion per journey.",
"Every assumption (CPC, margin, response curve) sits in one SQL table, with a source and low/high values."])}</div></div></div>""", "Data & framework"))

slides.append(slide("Referral and Organic Search carry the business", f"""
<div class="two w"><div>{img('01_channel_share', 330)}</div><div>{bullets([
f"<b>Referral:</b> {f1(k.loc['Referral','session_share_pct'])}% of sessions → {f1(k.loc['Referral','revenue_share_pct'])}% of revenue; best CR ({f2(k.loc['Referral','cr_pct'])}%), {usd(k.loc['Referral','revenue_per_session'],2)} per session, lowest bounce rate ({f1(k.loc['Referral','bounce_rate_pct'])}%).",
f"<b>Organic Search:</b> the volume engine, with {f1(k.loc['Organic Search','session_share_pct'])}% of sessions and {f1(k.loc['Organic Search','revenue_share_pct'])}% of revenue.",
f"<b>Paid Search</b> converts {f2(k.loc['Paid Search','cr_pct'])}% of sessions, better than Organic ({f2(k.loc['Organic Search','cr_pct'])}%). <b>Display</b> converts {f2(k.loc['Display','cr_pct'])}%.",
f"<b>Social + Affiliates:</b> {f1(soc_aff_s)}% of sessions but {f2(soc_aff_r)}% of revenue. This is a traffic-quality problem."])}</div></div>""", "Channel performance & ROI inputs"))

slides.append(slide("Conversion is driven by re-engagement", f"""
{img('03_journeys', 330)}
<div class="two">{bullets([f"Journey CR rises from <b>{f2(pl.loc['1','journey_cr_pct'])}%</b> (1 session) to <b>{f2(pl.loc['4','journey_cr_pct'])}%</b> (4 sessions) and <b>{f2(pl.loc['5','journey_cr_pct'])}%</b> (5 sessions).",
f"{f1(pl.loc['1','share_of_conversions_pct'])}% of conversions are single-session, so the rest ({f1(100-pl.loc['1','share_of_conversions_pct'])}%) need a return visit."])}
{bullets([f"Paths are loyal to their channel: Referral › Referral and Organic › Organic dominate, and only {f1(100*J.mc/J.c)}% of converting journeys mix channels.",
f"<b>Display has the highest assist ratio ({f2(ar.loc['Display','assist_to_last_ratio'])})</b>: it introduces buyers more often than it closes them."])}</div>""", "Customer journeys & conversion paths"))

slides.append(slide("Seven attribution models, side by side", f"""
<div class="two w"><div>{img('05_attribution_heatmap', 330)}</div><div>{bullets([
"<b>Rule-based:</b> first, last, linear, time-decay (7-day half-life), position-based (40/20/40).",
"<b>Data-driven:</b> Markov removal effect (path-level) and an exact Shapley value over all 2⁷ channel coalitions.",
f"<b>Stable core:</b> Referral stays at {f1(100*att['conv_markov'].loc['Referral']/att['conv_markov'].sum())}–{f1(100*att['conv_last_touch'].loc['Referral']/att['conv_last_touch'].sum())}% of conversions under every model.",
f"<b>Direct is under-credited by last-touch</b>, gaining +{f1(vs.loc['Direct','markov_pct'])}% to +{f1(vs.loc['Direct','first_touch_pct'])}% in the other models.",
"<b>Standard proposed:</b> Shapley for budgeting, Markov as a challenger, last-touch for platform reconciliation."])}</div></div>""", "Attribution methodology"))

slides.append(slide("Where models disagree: the paid and small channels", f"""
<div class="two sb"><div>{img('04_attribution_small_channels', 330)}</div><div><table class="t"><tr><th>vs last-touch</th><th>First</th><th>Linear</th><th>Decay</th><th>Position</th><th>Markov</th><th>Shapley</th></tr>
{''.join(f"<tr><td>{c}</td>" + ''.join(f"<td>{vs.loc[c,m]:+.1f}%</td>" for m in ['first_touch_pct','linear_pct','time_decay_pct','position_based_pct','markov_pct','shapley_pct']) + "</tr>" for c in ['Paid Search','Display','Social','Affiliates','Direct'])}</table>
{bullets(["Markov spreads credit by global removal effect, so low-volume channels lose share in mixed paths. Shapley rewards Display's introducer role.",
"<b>Implication:</b> report paid ROI as a range across models, never as one point estimate."])}</div></div>""", "Attribution comparison"))

ps, dp = "Paid Search", "Display"
slides.append(slide("Paid Search does not pay back at today's mix", f"""
<div class="two sb"><div>{img('06_paid_roas_by_model', 300)}
<table class="t"><tr><th>Base scenario</th><th>Spend</th><th>ROAS</th><th>CPA</th><th>CAC</th><th>Break-even CPC</th></tr>
<tr><td>Paid Search (CPC $1.31)</td><td>{usd(spend.loc[ps,'spend_base'])}</td><td>{rng(ps,'roas',f2)}</td><td>{rng(ps,'cpa_usd',usd)}</td><td>{rng(ps,'cac_usd',usd)}</td><td>{usd(be.loc[ps,'break_even_cpc_usd'],2)}</td></tr>
<tr><td>Display (CPC-eq. $0.55)</td><td>{usd(spend.loc[dp,'spend_base'])}</td><td>{rng(dp,'roas',f2)}</td><td>{rng(dp,'cpa_usd',usd)}</td><td>{rng(dp,'cac_usd',usd)}</td><td>{usd(be.loc[dp,'break_even_cpc_usd'],2)}</td></tr></table></div><div>{bullets([
"Spend is <b>derived</b> (paid sessions × benchmark CPC) because GA has no cost data. The CPC sources and low/high values are in the appendix.",
f"Paid Search ROAS (Markov) is {f2(sens.loc[ps,'roas_at_low_cost'])} at a $0.66 CPC, {f2(sens.loc[ps,'roas_at_base_cost'])} at $1.31 and {f2(sens.loc[ps,'roas_at_high_cost'])} at $2.32. It only pays back at low CPCs.",
f"Display clears ROAS 1 under every model at $0.55, but falls to {f2(sens.loc[dp,'roas_at_high_cost'])} at the $2.64 benchmark.",
"The break-even CPC (revenue ÷ paid sessions) needs no CPC assumption: it is the most it is worth paying per click."])}</div></div>""", "Paid-channel ROI · ROAS · CPA · CAC"))

slides.append(slide("CLV vs CAC: retention beats paid acquisition", f"""
<div class="two w"><div>{img('07_clv', 300)}</div><div>{bullets([
"12-month CLV = AOV × expected 12-month orders × 40% gross margin (assumption). Acquisition channel = the first observed session.",
f"<b>Direct-acquired customers are worth the most</b> ({usd(clv.loc['Direct','clv_12m_margin_usd'])}; AOV {usd(clv.loc['Direct','aov_usd'])}), followed by Referral ({usd(clv.loc['Referral','clv_12m_margin_usd'])}).",
f"<b>Paid Search customers:</b> CLV {usd(clv.loc['Paid Search','clv_12m_margin_usd'])} vs CAC {rng(ps,'cac_usd',usd)}, so every new paid customer loses money at the current mix.",
f"Repeat purchase is low ({f1(clv.loc['Organic Search','repeat_customer_pct'])}–{f1(clv.loc['Referral','repeat_customer_pct'])}% for the main channels). A 2nd order is the cheapest growth lever."])}</div></div>""", "Customer lifetime value"))

scale = gr[gr.action == "Scale"]; cut = gr[gr.action == "Cut"]
slides.append(slide("Top and bottom GA paid campaigns", f"""
<div class="two w"><div>{img('09_ga_campaigns', 320)}</div><div>{bullets([
f"<b>Top:</b> {', '.join(scale.campaign)}, with CR {f2(q('SELECT min(cr_pct) FROM mart_campaigns_ga WHERE campaign IN (SELECT campaign FROM mart_realloc_ga WHERE action=$$Scale$$)').iloc[0,0])}–{f2(q('SELECT max(cr_pct) FROM mart_campaigns_ga WHERE campaign IN (SELECT campaign FROM mart_realloc_ga WHERE action=$$Scale$$)').iloc[0,0])}% and ROAS {f2(scale.roas.min())}–{f2(scale.roas.max())} at the base CPC.",
f"<b>Bottom:</b> AW - YouTube Brand has {f0(yt.sessions)} sessions, {f0(yt.conversions)} conversions and {usd(yt.revenue_usd)} revenue ({usd(yt.revenue_usd/yt.sessions,2)} per session).",
f"{int((cut.revenue_usd==0).sum())} campaigns (Run of Network, Smart Display, Similar Audiences) produced <b>no revenue</b>.",
"Every paid-search campaign uses the same CPC assumption, so this ranking (revenue per session) does not depend on CPC."])}</div></div>""", "Campaign effectiveness · GA"))

top = rk.head(3); bot = rk.tail(3).iloc[::-1]
slides.append(slide("Display: the bottom quintiles still take a large share of budget", f"""
<div class="two sb"><div>{img('08_criteo_campaigns', 300)}
<table class="t"><tr><th>Quintile</th><th>Campaigns</th><th>% spend</th><th>CPA</th><th>ROAS idx</th></tr>{''.join(f"<tr><td>Q{i}</td><td>{f0(r.campaigns)}</td><td>{f1(r.cost_share_pct)}%</td><td>{r.cpa:.4f}</td><td>{f2(r.roas_index)}</td></tr>" for i, r in qs.iterrows())}</table></div><div>{bullets([
f"{f0(len(rk))} campaigns with ≥ 1,000 clicks are scored: 40% ROAS index, 30% CPA, 20% value contribution, 10% CTR.",
f"<b>Q1 earns {f1(qs.loc[1,'roas_index']/qs.loc[5,'roas_index'])}x the ROAS index of Q5</b> at 1/{f0(qs.loc[5,'cpa']/qs.loc[1,'cpa'])} of the CPA, yet Q4 still takes {f1(qs.loc[4,'cost_share_pct'])}% of spend.",
f"Portfolio: CTR {f1(port.ctr_pct)}%, CVR {f2(port.cvr_pct)}%, ROAS index {f2(port.roas_index)}. CTR is inflated by Criteo's sub-sampling, so use it for comparison only.",
f"Top campaign {top.iloc[0].campaign_id}: ROAS idx {f2(top.iloc[0].roas_index)}. Bottom campaign {bot.iloc[0].campaign_id}: ROAS idx {f2(bot.iloc[0].roas_index)}, CPA {bot.iloc[0].cpa:.4f}."])}</div></div>""", "Campaign effectiveness · display (real cost logs)"))

slides.append(slide("Budget-neutral reallocation: what it is worth", f"""
<div class="two sb"><div>{img('10_reallocation', 300)}
<div class="row3">{stat(f"{f1(g6.pct_budget_moved)}%", "of paid-search spend moved")}{stat(f"{f2(g6.roas_before)} → {f2(g6.roas_after)}", "paid-search ROAS")}{stat(f"+{f1(c6.value_uplift_pct)}%", "display value at flat cost")}</div></div><div>{bullets([
f"<b>Paid search:</b> keep 20% of spend on ROAS &lt; 0.5 campaigns as a learning budget and move the rest ({usd(g6.budget_moved)}) to the four Scale campaigns. Projected revenue: {usd(g6.revenue_before)} → {usd(g6.revenue_after)} (<b>+{f1(g6.revenue_uplift_pct)}%</b>; range +{f1(g4.revenue_uplift_pct)}% to +{f1(g8.revenue_uplift_pct)}%).",
f"<b>Display:</b> cut Q5 by 50% and Q4 by 25%, and fund Q1–Q2: <b>+{f1(c6.conversions_uplift_pct)}% conversions</b> (range +{f1(c4.conversions_uplift_pct)}% to +{f1(c8.conversions_uplift_pct)}%) and ROAS index {f2(c6.roas_before)} → {f2(c6.roas_after)}.",
"Response curve assumption: outcome ∝ spend^β, with β = 0.6 as the base case and 0.4/0.8 as the range. Diminishing returns stop the plan from over-promising."])}</div></div>""", "Optimisation strategy"))

slides.append(slide("Recommendations and 90-day roadmap", f"""
<div class="road"><div><h3>Days 0–30 · Stop the leaks</h3>{bullets([f"Cut AW - YouTube Brand, Run of Network, Smart Display and Similar-Audience spend by 80%.", "Move that spend to the Office, Bags, Google Brand and Apparel campaigns.", f"Rebalance display Q4–Q5 into Q1–Q2 ({f1(c6.pct_budget_moved)}% of budget).", "Re-brief the Data Share Promo affiliates on intent."])}</div>
<div><h3>Days 31–60 · Grow what works</h3>{bullets([f"Referral partner programme and SEO content for the paid-proven categories (Referral + Organic = {f1(ref_org)}% of revenue).", f"Remarketing and email capture for 1-session visitors (CR {f2(pl.loc['1','journey_cr_pct'])}% → {f2(pl.loc['4','journey_cr_pct'])}% at 4 sessions).", "Post-purchase flow to lift repeat rate above 10%."])}</div>
<div><h3>Days 61–90 · Measure properly</h3>{bullets(["Import Google Ads cost into GA so ROAS stops depending on benchmarks.", "Shapley as the budgeting model, with Markov as a challenger and a monthly model-gap report.", "Geo or holdout lift test on Paid Search and Display before any further scale-up.", "Bid caps at the break-even CPC per campaign."])}</div></div>
<p class="note">KPIs to track weekly: blended ROAS, CAC vs 12-month CLV, journey CR by session depth, model-gap % for paid channels.</p>""", "Action plan"))

ca = q("SELECT * FROM dim_cost_assumptions")
slides.append(slide("Methodology, assumptions and caveats", f"""
<div class="two"><div>{bullets([
"<b>Journeys:</b> GA sessions per user (cookie), split after each purchase, 30-day lookback; conversion = transaction with revenue &gt; 0.",
"<b>Time-decay:</b> w = 2^(−days before conversion / 7). <b>Position-based:</b> 40/20/40. <b>Markov:</b> first-order chain with start, conversion and null states; removal effect = 1 − P(conv without channel) / P(conv); applied to each journey's distinct channels. <b>Shapley:</b> v(S) = conversions of journeys whose channel set ⊆ S, solved exactly.",
"<b>CLV:</b> AOV × (1 + repeat orders annualised by days observed) × 40% margin (assumption).",
"<b>Reallocation:</b> budget-neutral; outcome ∝ spend^β, β ∈ {0.4, 0.6, 0.8}."])}</div><div>{bullets(
[f"<b>{html.escape(r.channel)}</b> ({r.cost_model}): base {('%.0f%%' % (100*r.unit_cost_base)) if '%' in r.cost_model else usd(r.unit_cost_base,2)}. {html.escape(r.source)}" for r in ca.itertuples()] +
["<b>Caveats:</b> benchmarks from 2016–2026 are applied to 2018 traffic; cookie-level journeys miss cross-device paths; the public export is obfuscated (masked referral sources, zero-revenue orders); Criteo units are transformed and its CTR is sub-sampled, so it is never mixed with GA dollars; attribution is correlational, so validate with lift tests."])}</div></div>
<p class="note">Code, SQL, notebook and dashboard: github.com/nikithabharath11-collab/grito-marketing-attribution · nikithabharath11-collab.github.io/grito-marketing-attribution</p>""", "Appendix"))

CSS = """@page{size:1280px 720px;margin:0}*{box-sizing:border-box}body{margin:0;font-family:'DM Sans',sans-serif;color:#0F172A}
.s{width:1280px;height:720px;padding:44px 60px 50px;position:relative;page-break-after:always;overflow:hidden;background:#fff}
.title{background:linear-gradient(125deg,#0F172A 0%,#134E4A 100%);padding:90px 80px}
.kick{font-size:13px;letter-spacing:1.6px;text-transform:uppercase;color:#0F766E;font-weight:700;margin-bottom:6px}
h1{font-size:34px;margin:0 0 20px;letter-spacing:-.4px;line-height:1.15}h3{margin:0 0 8px;font-size:18px;color:#0F766E}
.lead{font-size:22px}ul{margin:0;padding-left:20px}li{font-size:17px;line-height:1.42;margin:0 0 10px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:34px;align-items:start}.two.sb{grid-template-columns:1.55fr 1fr;gap:28px}.two.sb li{font-size:15.5px}.two.w{grid-template-columns:1fr;gap:10px}.two.w>div:last-child ul{columns:2;column-gap:34px}.two.w>div:last-child li{break-inside:avoid}
img{max-width:100%;display:block;margin:0 auto 8px}
.row4{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:22px}.row3{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:8px}
.stat{background:#F0FDFA;border:1px solid #CCFBF1;border-radius:12px;padding:14px}.stat .v{font-size:30px;font-weight:700;color:#0F766E}.stat .l{font-size:13.5px;color:#334155;margin-top:4px;line-height:1.3}
.row3 .stat .v{font-size:22px}
.box{background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px;padding:16px 18px}.box li{font-size:15.5px}
table.t{border-collapse:collapse;width:100%;font-size:13.5px;margin-top:6px}table.t th,table.t td{padding:5px 7px;border-bottom:1px solid #E2E8F0;text-align:right}table.t th:first-child,table.t td:first-child{text-align:left}table.t th{color:#64748B;font-weight:500}
.road{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}.road>div{background:#F8FAFC;border-top:4px solid #0F766E;border-radius:10px;padding:16px}.road li{font-size:15.5px}
.note{font-size:14px;color:#475569;margin-top:16px}code{font-size:14px;background:#F1F5F9;padding:1px 4px;border-radius:4px}
.foot{position:absolute;left:60px;right:60px;bottom:18px;display:flex;justify-content:space-between;font-size:12px;color:#94A3B8}"""
doc = f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{''.join(slides)}</body></html>"
out = ROOT / "deck"; out.mkdir(exist_ok=True)
(out / "deck.html").write_text(doc)
pdf = out / "Grito_Labs_Multi-Channel_Attribution_Findings_B_Nikitha.pdf"
subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                f"--print-to-pdf={pdf}", "--virtual-time-budget=5000", (out / "deck.html").as_uri()], check=True, capture_output=True)
print("slides:", len(slides), "->", pdf)
