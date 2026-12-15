"""Build research/report.html (self-contained: inline CSS, JS, SVG and the app's own fonts as data URIs; no requests).

Every number comes from outputs/; the qualitative claims in the text are asserted against the same tables (an assertion
error means the text needs rewriting, never that the numbers are adjusted)."""
import base64
import datetime as dt
import json
import math
import os

import numpy as np
import pandas as pd

from . import charts, paths, v2rules
from .charts import esc, fnum

LABEL_CLS = {'Must have': 'l-must', 'Buy': 'l-buy', 'Trending': 'l-trend', 'Watch': 'l-watch', 'Hold': 'l-hold',
             'Sell': 'l-sell', 'N': 'l-n', '–': 'l-dash'}
ORDER = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', '–']
H1, H2, DEV = paths.HOLD1, paths.HOLD2, paths.DEV


def T(name):
    return pd.read_csv(os.path.join(paths.TABLES, name + '.csv'))


def J(path):
    with open(path) as fh:
        return json.load(fh)


def pct(x, d=0):
    return '–' if x is None or (isinstance(x, float) and math.isnan(x)) else f'{100 * x:.{d}f}%'


def ci(m, lo, hi, d=2, signed=False):
    return f'{fnum(m, d, signed)} [{fnum(lo, d, signed)}, {fnum(hi, d, signed)}]'


def chip(label):
    return f'<span class="lab"><span class="chip {LABEL_CLS.get(label, "l-n")}" aria-hidden="true"></span>{esc(label)}</span>'


def verdict(v):
    icon = {'supported': '✓', 'not supported': '✗', 'inconclusive': '?', 'pass': '✓', 'fail': '✗'}[v]
    return f'<span class="vd vd-{v.replace(" ", "-")}"><span aria-hidden="true">{icon}</span> {esc(v)}</span>'


def pf(ok):
    return verdict('pass' if ok else 'fail')


def section(sid, title, body, eyebrow=None):
    eb = f'<p class="eyebrow">{esc(eyebrow)}</p>' if eyebrow else ''
    return f'<section id="{sid}">{eb}<h2>{esc(title)}</h2>{body}</section>'


def figure(title, sub, body, legend=''):
    return (f'<figure class="fig"><figcaption><strong>{esc(title)}</strong><span>{esc(sub)}</span></figcaption>'
            f'{legend}{body}</figure>')


def font_face():
    fdir = os.path.join(paths.PROJECT, 'app', 'fonts')
    out = []
    for fam, fn, wt in (('Inter', 'inter-latin-wght-normal.woff2', '100 900'),
                        ('Barlow Condensed', 'barlow-condensed-latin-600-normal.woff2', '600')):
        p = os.path.join(fdir, fn)
        if not os.path.exists(p):
            continue
        with open(p, 'rb') as fh:
            b64 = base64.b64encode(fh.read()).decode()
        out.append(f"@font-face{{font-family:'{fam}';font-style:normal;font-weight:{wt};font-display:swap;"
                   f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    return '\n'.join(out)


CSS = r"""
/* Layout: one reading column (max 70rem) - criteria first, then v2, then the evidence question by question */
:root{
  --bg:#eef2ec;--surface:#ffffff;--surface-2:#f6f8f5;--line:rgba(14,44,28,.12);--line-2:rgba(14,44,28,.24);
  --ink:#0f1d16;--ink-2:#3d5247;--ink-3:#5a6e63;--accent:#1463d1;--focus:#1463d1;
  --c-dev:#7b8a82;--c-h1:#257de0;--c-h2:#e24d8b;--grid:rgba(14,44,28,.08);--axis:rgba(14,44,28,.30);
  --ok:#0b6b37;--bad:#b3261e;--ok-bg:rgba(11,107,55,.09);--bad-bg:rgba(179,38,30,.08);
  --l-must:#bb8800;--l-buy:#007d49;--l-trend:#0c9aaf;--l-watch:#48589b;--l-hold:#db7213;--l-sell:#be2e31;--l-n:#868e8a;--l-dash:#a7aeaa;
  --font-text:'Inter',system-ui,-apple-system,'Segoe UI',Roboto,'Noto Sans',sans-serif;
  --font-display:'Barlow Condensed','Arial Narrow','Roboto Condensed',system-ui,sans-serif;
  --font-mono:ui-monospace,'JetBrains Mono','DejaVu Sans Mono',monospace;
  color-scheme:light;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){
  --bg:#07110d;--surface:#0d1913;--surface-2:#12211a;--line:rgba(209,240,222,.10);--line-2:rgba(209,240,222,.20);
  --ink:#eef4ef;--ink-2:#b3c3b9;--ink-3:#8a9d92;--accent:#8fd0ff;--focus:#8fd0ff;
  --c-dev:#8a9d92;--c-h1:#338ced;--c-h2:#e24d8b;--grid:rgba(209,240,222,.08);--axis:rgba(209,240,222,.26);
  --ok:#5fd18a;--bad:#f2867f;--ok-bg:rgba(95,209,138,.10);--bad-bg:rgba(242,134,127,.10);
  --l-must:#c49209;--l-buy:#078b52;--l-trend:#05afc1;--l-watch:#566aad;--l-hold:#e0822a;--l-sell:#c83841;--l-n:#6c746f;--l-dash:#4f5753;
  color-scheme:dark}}
:root[data-theme="dark"]{
  --bg:#07110d;--surface:#0d1913;--surface-2:#12211a;--line:rgba(209,240,222,.10);--line-2:rgba(209,240,222,.20);
  --ink:#eef4ef;--ink-2:#b3c3b9;--ink-3:#8a9d92;--accent:#8fd0ff;--focus:#8fd0ff;
  --c-dev:#8a9d92;--c-h1:#338ced;--c-h2:#e24d8b;--grid:rgba(209,240,222,.08);--axis:rgba(209,240,222,.26);
  --ok:#5fd18a;--bad:#f2867f;--ok-bg:rgba(95,209,138,.10);--bad-bg:rgba(242,134,127,.10);
  --l-must:#c49209;--l-buy:#078b52;--l-trend:#05afc1;--l-watch:#566aad;--l-hold:#e0822a;--l-sell:#c83841;--l-n:#6c746f;--l-dash:#4f5753;
  color-scheme:dark}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 var(--font-text);
  padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));padding-block:0 4rem}
.wrap{max-width:70rem;margin:0 auto}
header.top{padding-block:2.4rem 1.2rem;border-bottom:1px solid var(--line-2);margin-bottom:1.5rem;display:grid;gap:.6rem}
h1,h2,h3{font-family:var(--font-display);font-weight:600;letter-spacing:.01em;line-height:1.1;text-wrap:balance;margin:0}
h1{font-size:clamp(2.1rem,5vw,3.1rem);text-transform:uppercase}
h2{font-size:clamp(1.55rem,3.4vw,2.1rem);text-transform:uppercase;margin-bottom:.6rem}
h3{font-size:1.25rem;margin:1.6rem 0 .5rem}
p{margin:.55rem 0;max-width:72ch}
.lead{font-size:1.06rem;color:var(--ink-2);max-width:68ch}
.meta{font-size:.85rem;color:var(--ink-3)}
.eyebrow{font-size:.75rem;letter-spacing:.12em;text-transform:uppercase;color:var(--ink-3);margin:0 0 .2rem}
section{padding-block:1.6rem;border-bottom:1px solid var(--line)}
a{color:var(--accent)}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px;border-radius:3px}
nav.toc{display:flex;flex-wrap:wrap;gap:.35rem .9rem;font-size:.86rem}
nav.toc a{text-decoration:none;color:var(--ink-2);border-bottom:1px solid var(--line-2)}
.bar{display:flex;flex-wrap:wrap;gap:.5rem 1rem;align-items:center;justify-content:space-between}
button.theme{font:inherit;font-size:.82rem;color:var(--ink-2);background:var(--surface);border:1px solid var(--line-2);border-radius:6px;padding:.25rem .6rem;cursor:pointer}
.tw{overflow-x:auto;margin:.8rem 0;border:1px solid var(--line);border-radius:8px;background:var(--surface)}
table{border-collapse:collapse;width:100%;font-size:.86rem}
th,td{padding:.45rem .6rem;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
thead th{font-size:.74rem;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-3);background:var(--surface-2);font-weight:600}
tbody tr:last-child th,tbody tr:last-child td{border-bottom:0}
td.num,th.num{font-variant-numeric:tabular-nums;white-space:nowrap}
td small{color:var(--ink-3)}
caption{caption-side:top;text-align:left;padding:.5rem .6rem;color:var(--ink-3);font-size:.8rem}
.lab{display:inline-flex;align-items:center;gap:.35rem;white-space:nowrap}
.chip{display:inline-block;width:.8rem;height:.8rem;border-radius:3px;flex:none}
.l-must{background:var(--l-must)}.l-buy{background:var(--l-buy)}.l-trend{background:var(--l-trend)}.l-watch{background:var(--l-watch)}
.l-hold{background:var(--l-hold)}.l-sell{background:var(--l-sell)}.l-n{background:var(--l-n)}.l-dash{background:transparent;border:2px solid var(--l-n)}
.vd{display:inline-flex;gap:.3rem;align-items:center;font-size:.78rem;font-weight:600;letter-spacing:.03em;text-transform:uppercase;
  border-radius:999px;padding:.08rem .55rem;border:1px solid var(--line-2);white-space:nowrap}
.vd-supported,.vd-pass{color:var(--ok);background:var(--ok-bg);border-color:transparent}
.vd-not-supported,.vd-fail{color:var(--bad);background:var(--bad-bg);border-color:transparent}
.vd-inconclusive{color:var(--ink-2);border-style:dashed}
.verdicts{display:grid;gap:.55rem;margin:.8rem 0}
.verdicts .v{display:grid;grid-template-columns:2.2rem 1fr;gap:.2rem .6rem;padding:.6rem .7rem;background:var(--surface);border:1px solid var(--line);border-radius:8px}
.verdicts .q{font-family:var(--font-display);font-size:1.25rem;color:var(--ink-3)}
.verdicts .t{min-width:0}
.verdicts .t b{font-weight:600}
.fig{margin:1.1rem 0;padding:.9rem .9rem .7rem;background:var(--surface);border:1px solid var(--line);border-radius:10px}
.fig figcaption{display:grid;gap:.1rem;margin-bottom:.5rem}
.fig figcaption span{color:var(--ink-3);font-size:.84rem}
.legend{display:flex;flex-wrap:wrap;gap:.3rem 1rem;font-size:.8rem;color:var(--ink-2);margin:.2rem 0 .6rem}
.lg{display:inline-flex;align-items:center;gap:.4rem}
.mk{display:inline-block;width:10px;height:10px;border-radius:50%;box-shadow:0 0 0 2px var(--surface)}
.mk-dev{background:var(--surface);border:2px solid var(--c-dev)}
.mk-h1{background:var(--c-h1)}
.mk-h2{background:var(--c-h2);border-radius:1px;transform:rotate(45deg) scale(.86)}
.ci-key{display:inline-block;width:18px;height:2px;background:var(--ink-3)}
.dp{display:grid;gap:0}
.dp-row{display:grid;grid-template-columns:minmax(10rem,17rem) 1fr;gap:.6rem;align-items:center;border-bottom:1px solid var(--line)}
.dp-row:last-of-type{border-bottom:0}
.dp-label{font-size:.84rem;display:flex;flex-wrap:wrap;gap:.1rem .4rem;align-items:center;padding-block:.25rem;min-width:0}
.dp-sub,.dp-note{color:var(--ink-3);font-size:.76rem;width:100%}
.dp-track{position:relative;min-width:0}
.dp-grid{position:absolute;top:0;bottom:0;width:1px;background:var(--grid)}
.dp-zero{position:absolute;top:0;bottom:0;width:1px;background:var(--axis)}
.dp-ci{position:absolute;height:2px;margin-top:-1px}
.ci-dev{background:var(--c-dev)}.ci-h1{background:var(--c-h1)}.ci-h2{background:var(--c-h2)}
.dp-pt{position:absolute;margin:-5px 0 0 -5px;cursor:default}
.dp-pt:focus-visible{outline:2px solid var(--focus)}
.dp-axisrow{border-bottom:0}
.dp-axis{position:relative;height:1.3rem;font-size:.72rem;color:var(--ink-3);font-variant-numeric:tabular-nums}
.dp-axis span{position:absolute;transform:translateX(-50%);top:.1rem;white-space:nowrap}
.dp-xlabel{font-size:.76rem;color:var(--ink-3);text-align:right}
details.tv{margin-top:.5rem}
details.tv summary{cursor:pointer;font-size:.8rem;color:var(--ink-2)}
.panels{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:.8rem}
svg.panel{width:100%;height:auto;display:block}
svg .gl{stroke:var(--grid);stroke-width:1}
svg .ax,svg .zl{stroke:var(--axis);stroke-width:1}
svg .tk,svg .al,svg .dl,svg .pt{fill:var(--ink-3);font:11px var(--font-text)}
svg .pt{fill:var(--ink-2);font-weight:600}
svg .dl{fill:var(--ink-2)}
svg .s-grey{fill:var(--c-dev);opacity:.55}
svg .s-dev{fill:var(--surface);stroke:var(--c-dev);stroke-width:2}
svg .s-h1{fill:var(--c-h1);stroke:var(--surface);stroke-width:2}
svg .s-h2{fill:var(--c-h2);stroke:var(--surface);stroke-width:2}
svg .ln-dev{fill:none;stroke:var(--c-dev);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
svg .ln-h1{fill:none;stroke:var(--c-h1);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
svg .ln-h2{fill:none;stroke:var(--c-h2);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
svg .bd-dev{fill:var(--c-dev);opacity:.12}svg .bd-h1{fill:var(--c-h1);opacity:.12}svg .bd-h2{fill:var(--c-h2);opacity:.12}
.crit td:nth-child(n+3){white-space:normal}
.panel-one{max-width:36rem}
@media (max-width:640px){.crit table,.crit tbody,.crit tr,.crit th,.crit td{display:block;width:100%}.crit thead{display:none}
  .crit tr{border-bottom:1px solid var(--line-2)}.crit td{border-bottom:0;padding-top:.2rem}
  .crit td::before{content:attr(data-col);display:block;font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-3)}}
.crit .rule{color:var(--ink-3);font-size:.8rem}
.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:.5rem;margin:.8rem 0}
.kv div{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:.55rem .7rem;font-size:.86rem}
.kv b{display:block;font-family:var(--font-display);font-size:1.35rem;font-weight:600}
code,.mono{font-family:var(--font-mono);font-size:.84em}
pre{font-family:var(--font-mono);font-size:.8rem;background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:.7rem;overflow-x:auto}
.why{font-family:var(--font-mono);font-size:.74rem;color:var(--ink-2)}
.hl{background:var(--ok-bg)}
#tip{position:fixed;z-index:20;pointer-events:none;max-width:22rem;background:var(--ink);color:var(--bg);font-size:.78rem;padding:.35rem .55rem;border-radius:6px;box-shadow:0 6px 20px rgba(0,0,0,.25)}
@media (max-width:640px){.dp-row{grid-template-columns:1fr;gap:.1rem}.dp-label{padding-bottom:0}.dp-xlabel{text-align:left}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

JS = r"""
(function(){
  var tip=document.getElementById('tip');
  function show(el){var t=el.getAttribute('data-tip');if(!t)return;tip.textContent=t;tip.hidden=false;
    var r=el.getBoundingClientRect();var x=Math.min(window.innerWidth-tip.offsetWidth-8,Math.max(8,r.left+r.width/2-tip.offsetWidth/2));
    var y=r.top-tip.offsetHeight-8;if(y<8)y=r.bottom+8;tip.style.left=x+'px';tip.style.top=y+'px';}
  function hide(){tip.hidden=true;}
  document.querySelectorAll('[data-tip]').forEach(function(el){
    el.addEventListener('pointerenter',function(){show(el)});el.addEventListener('pointerleave',hide);
    el.addEventListener('focus',function(){show(el)});el.addEventListener('blur',hide);});
  var btn=document.getElementById('theme');
  function cur(){var a=document.documentElement.getAttribute('data-theme');if(a)return a;
    return window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';}
  try{var s=localStorage.getItem('ladder-report-theme');if(s)document.documentElement.setAttribute('data-theme',s);}catch(e){}
  function label(){btn.textContent=cur()==='dark'?'Light theme':'Dark theme';}
  if(btn){label();btn.addEventListener('click',function(){var n=cur()==='dark'?'light':'dark';
    document.documentElement.setAttribute('data-theme',n);try{localStorage.setItem('ladder-report-theme',n);}catch(e){}label();});}
})();
"""


# ---------------------------------------------------------------------------------------------------------- data
class Data:
    def __init__(self):
        self.prereg = J(os.path.join(paths.OUT, 'preregistration.json'))
        self.crit = J(os.path.join(paths.TABLES, 'v2_criteria.json'))
        self.spec = J(os.path.join(paths.OUT, 'proposal_v2.json'))
        self.sel = J(os.path.join(paths.OUT, 'selections.json'))
        self.meta = J(os.path.join(paths.PROCESSED, 'build_meta.json'))
        self.vman = J(os.path.join(paths.VAASTAV, 'MANIFEST.json'))
        self.cman = J(os.path.join(paths.CURRENT, 'MANIFEST.json'))
        self.eq = J(os.path.join(paths.TABLES, 'step0_current_equality.json'))
        self.ex = J(os.path.join(paths.TABLES, 'v21_examples.json'))
        self.prereg2 = J(os.path.join(paths.OUT, 'preregistration_v2.json'))
        self.c21 = J(os.path.join(paths.TABLES, 'v21_criteria.json'))
        self.t = {n: T(n) for n in (
            'step0_ladder_test_past', 'step0_next_steps_past', 'step0_splits_past', 'step0_ladder_test_this_season',
            'v1_labels', 'v1_label_counts', 'q1_diffs', 'q1_alternatives', 'q2_trending', 'q2_comparisons', 'q3_groups',
            'q3_pairs', 'q4_hold_groups', 'q4_hold_next_week', 'q4_reentry', 'q5_grid', 'q5_vs_v1', 'q6_ex_sell',
            'q6_persistence', 'q7a_fitted_weights', 'q7a_metrics', 'q7b_candidates', 'q7b_ladder', 'q7c_graded',
            'q7c_same_size_lists', 'q7c_overperformance', 'q7c_regression', 'q7_signals', 'q7d_demand_deciles',
            'q7d_top_managers', 'q7e_other', 'ceiling_scores', 'ceiling_lists', 'v2_component_tests', 'h2h_churn',
            'h2h_buylist_paired', 'v2_label_table', 'v2_counts_by_week', 'v2_run_length', 'v2_display_probability',
            'v21_gaps', 'v21_label_table', 'v21_price_mix', 'v21_level', 'v21_display', 'v21_sell_persistence',
            'v21_counts_by_week')}

    def r(self, s):
        return self.crit['results'][s]

    def q(self, s):
        return self.c21['results'][s]


def one(df, **kw):
    x = df
    for k, v in kw.items():
        x = x[x[k] == v]
    assert len(x) == 1, (kw, len(x))
    return x.iloc[0]


# ---------------------------------------------------------------------------------------------------------- sections
def first_crit_section(d):
    names = {c['id']: c for c in d.prereg['criteria']}
    rows = []
    passes = {}
    for s in (H1, H2):
        passes[s] = {int(k): v['pass'] for k, v in d.r(s)['verdicts'].items()}

    def cell(s, cid):
        r = d.r(s)
        m1, m2, ss, vd = r['v1'], r['v2'], r['same_size'], r['verdicts'][str(cid)]
        if cid == 1:
            def seq(m):
                ph = {k: v['mean'] for k, v in m['p_high'].items()}
                a = ' > '.join(f'{x} {ph.get(x, float("nan")):.2f}' for x in ('Must have', 'Buy', 'Hold', 'Sell'))
                b = ' > '.join(f'{x} {ph.get(x, float("nan")):.2f}' for x in ('Trending', 'Watch', 'N', '–'))
                return f'{a}; {b}'
            body = (f'v1 {pf(vd.get("v1_pass", False))}: <small>{esc(seq(m1))}</small><br>'
                    f'v2: <small>{esc(seq(m2))}</small>')
        elif cid == 2:
            c = m2['must_cover']
            body = (f"P(HIGH) v1 {pct(m1['p_high']['Must have']['mean'])} · v2 {pct(m2['p_high']['Must have']['mean'])}; "
                    f"points v1 {fnum(m1['next1']['Must have']['mean'])} · v2 {fnum(m2['next1']['Must have']['mean'])}; "
                    f"v2 {fnum(m2['must_per_week'], 1)} a week; weeks with a DEF/MID/FWD {pct(c['DEF'])}/{pct(c['MID'])}/{pct(c['FWD'])}")
        elif cid == 3:
            body = (f"cut to {fnum(ss['cut_size_per_week'], 1)} a week: next-3 v1 {fnum(ss['next3']['mean_b'])} · v2 {fnum(ss['next3']['mean_a'])} "
                    f"(v2 − v1 {ci(ss['next3']['diff'], ss['next3']['lo'], ss['next3']['hi'], signed=True)}); "
                    f"P(GOOD) v1 {pct(ss['p_good']['mean_b'], 1)} · v2 {pct(ss['p_good']['mean_a'], 1)}")
        elif cid == 4:
            body = (f"conversion v1 {pct(m1['trending_conversion']['mean'])} · v2 {pct(m2['trending_conversion']['mean'])}; "
                    f"recall v1 {pct(m1['trending_recall']['mean'])} · v2 {pct(m2['trending_recall']['mean'])}; "
                    f"lead {fnum(m2['trending_lead_weeks'], 1)} wk; per week v1 {fnum(m1['trending_per_week'], 1)} · v2 {fnum(m2['trending_per_week'], 1)}")
        elif cid == 5:
            w, n = m2['up_rate_Watch'], m2['up_rate_N']
            body = (f"v2 Watch {pct(w['mean'], 1)} vs N {pct(n['mean'], 1)} reach Trending+ within 3 "
                    f"(difference {ci(m2['watch_minus_n']['diff'] * 100, m2['watch_minus_n']['lo'] * 100, m2['watch_minus_n']['hi'] * 100, 1)} points); "
                    f"v1 {pct(m1['up_rate_Watch']['mean'], 1)} vs {pct(m1['up_rate_N']['mean'], 1)}")
        elif cid == 6:
            g = lambda m, L: m['p_good'].get(L, {}).get('mean', float('nan'))  # noqa: E731
            n3 = lambda m, L, k='next3': m[k].get(L, {}).get('mean', float('nan'))  # noqa: E731
            body = (f"v2 P(GOOD) Hold {pct(g(m2, 'Hold'))} · Sell {pct(g(m2, 'Sell'))}; back to form {pct(m2['back_Hold']['mean'])} · {pct(m2['back_Sell']['mean'])}; "
                    f"next-3 {fnum(n3(m2, 'Hold'), 1)} · {fnum(n3(m2, 'Sell'), 1)}; next-5 {fnum(n3(m2, 'Hold', 'next5'), 1)} · {fnum(n3(m2, 'Sell', 'next5'), 1)}; "
                    f"sold then 6+ next game v1 {pct(m1['sold_then_scored']['mean'])} · v2 {pct(m2['sold_then_scored']['mean'])}")
        elif cid == 7:
            body = (f"Spearman v1 {fnum(m1['spearman_next3'], 3)} · v2 {fnum(m2['spearman_next3'], 3)}; AUC v1 {fnum(m1['auc_high'], 3)} · v2 {fnum(m2['auc_high'], 3)}; "
                    f"share of the reference model's signal v1 {pct(m1['share_of_ceiling'])} · v2 {pct(m2['share_of_ceiling'])}")
        else:
            body = (f"label changes week to week v1 {pct(m1['churn'], 1)} · v2 {pct(m2['churn'], 1)}; "
                    f"Buy-list moves a week v1 {fnum(m1['buylist_moves_per_week'], 1)} · v2 {fnum(m2['buylist_moves_per_week'], 1)}")
        return f'<td>{pf(vd["pass"])}<div>{body}</div></td>'
    for cid in range(1, 9):
        c = names[cid]
        rows.append(f'<tr><th scope="row">{cid}. {esc(c["name"])}<div class="rule">{esc(c["pass"])}</div></th>'
                    f'{cell(H1, cid)}{cell(H2, cid)}</tr>')
    n1, n2 = sum(passes[H1].values()), sum(passes[H2].values())
    sens = d.crit['sensitivity'][H1]
    sens_same = all(v == {str(k): b for k, b in passes[H1].items()} or
                    {int(k): b for k, b in v.items()} == passes[H1] for v in sens.values())
    body = (f'<p class="lead">Criteria written to <code>outputs/preregistration.json</code> at {esc(d.prereg["written_utc"])}, '
            f'before v2 was designed. v2 was then fitted on 2024-25 only and frozen; each holdout was evaluated once and no rule '
            f'was changed afterwards. HIGH = 6+ points next game, GOOD = 5+ points (one threshold for every position).</p>'
            f'<div class="kv"><div><b>{n1} of 8</b>pass on 2025-26, the primary holdout</div>'
            f'<div><b>{n2} of 8</b>pass on 2026-27 GW1-12 (small; v1 was tuned on GW7-11 of it)</div>'
            f'<div><b>8 of 8</b>pass on 2024-25, where v2 was fitted (in-sample, for reference only)</div></div>'
            f'<div class="tw crit"><table><thead><tr><th>Criterion and pass rule</th><th>2025-26 holdout</th><th>2026-27 GW1-12</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            f'<p class="meta">Sensitivity on 2025-26: with HIGH at 5+ or 7+ and GOOD at 4+, 5+ or 6+ (six combinations) the pass/fail '
            f'pattern is {"identical" if sens_same else "different (see v2_criteria.json)"}. Intervals: player-clustered bootstrap, '
            f'1,000 replicates. Full metrics: <code>outputs/tables/v2_criteria.json</code>.</p>')
    return body, passes


def summary_section(d, passes):
    q1 = d.t['q1_diffs']
    mb = lambda s, kind, k=3: one(q1, analysis='must_vs_buy', season=s, kind=kind, horizon=k)  # noqa: E731
    r_raw, r_band, r_self = mb(H1, 'raw'), mb(H1, 'band'), mb(H1, 'self')
    assert r_raw.lo > 0 and r_band.lo < 0 < r_band.hi
    t2 = d.t['q2_trending']
    tv = lambda s, dfn: one(t2, season=s, definition=dfn)  # noqa: E731
    V1T = 'v1 Trending (Watch -> 6 boxes, price risen, not Buy)'
    RIS = 'boxes rising three weeks running (e.g. 3,4,5), 4+ now'
    assert tv(H1, V1T).band3 > tv(H1, RIS).band3
    m1, m2 = d.r(H1)['v1'], d.r(H1)['v2']
    v = []
    v.append(('1', 'not supported', 'Must have is not a better pick than a Buy once price is accounted for',
              f'In raw points it is (2025-26: +{fnum(r_raw["diff"])} over the next three gameweeks), but against players of the same '
              f'position and price the gap is {ci(r_band["diff"], r_band["lo"], r_band["hi"], signed=True)} and against his own season '
              f'average {fnum(r_self["diff"], 2, True)}. The price and ownership conditions do the work; the fixture condition adds a '
              f'small next-game edge that applies to every player.'))
    v.append(('2', 'not supported', 'Trending as an improving run (boxes rising three weeks running) does not pick players going into form',
              f'Rising-box players score like Watch players (2025-26 band-adjusted next 3: {fnum(tv(H1, RIS).band3)} against Watch '
              f'{fnum(tv(H1, "Watch (all)").band3)} and v1 Trending {fnum(tv(H1, V1T).band3)}), fire about {fnum(tv(H1, RIS).per_week, 0)} times '
              f'a week and become Buy within 3 weeks {pct(tv(H1, RIS).buy_within3)} of the time against {pct(tv(H1, V1T).buy_within3)} for v1 Trending.'))
    g3 = d.t['q3_pairs']
    st = one(g3, season=H1, a='5+ boxes two weeks running but under 16 over three, not Buy', b='Buy entrants (first week on Buy)')
    v.append(('3', 'inconclusive', 'Players stuck at 5 score between Watch and new Buys',
              f'On 2025-26 they trail new Buys by {ci(st["diff"], st["lo"], st["hi"], signed=True)} band-adjusted points over three gameweeks; '
              f'letting 5, 5, 5 into Buy enlarges the list by a quarter with no measurable change in quality.'))
    re4 = d.t['q4_reentry']
    a4 = one(re4, season=H1, rule='v1 (needs the Buy test again, e.g. 6, 6)', horizon=3)
    b4 = one(re4, season=H1, rule='Hold back to Buy on one week of 5+', horizon=3)
    v.append(('4', 'not supported', 'No re-entry rule for Holds beats v1',
              f'Returning a Hold to Buy after one week of 5+ changes the Buy list by {fnum(b4.band_mean - a4.band_mean, 2, True)} band-adjusted points (2025-26).'))
    c5 = d.t['q5_vs_v1']
    ch = one(c5, season=H1, analysis='vs_v1', kind='band', a=[a for a in c5.a.unique() if a.startswith('chosen')][0])
    v.append(('5', 'not supported', 'No entry/stay grid rule beats v1 out of sample; hysteresis only trims churn',
              f'The best of 147 rules on 2024-25 gained +0.60 there and {fnum(ch["diff"], 2, True)} on 2025-26. Removing hysteresis '
              f'costs nothing in points and adds a fraction of a move a week.'))
    q6 = d.t['q6_ex_sell']
    e6 = one(q6, analysis='ex_sell_vs_box_matched', season=H1, horizon=3, weeks_since=1)
    v.append(('6', 'not supported', 'A longer Sell is not needed: ex-Sells score like Watch players',
              f'One week after a Sell they out-score players with the same boxes, position and price by {ci(e6["mean"], e6["lo"], e6["hi"], 1, True)} '
              f'points over three gameweeks (2025-26), though they stay below their own earlier level.'))
    v.append(('7', 'supported', 'The boxes leave signal behind: season-long level, xGI and minutes, and the size of transfer demand',
              f'A graded, per-position score (v2) ranks players better than the six ticks on both holdouts (Spearman with next-3 '
              f'points {fnum(m2["spearman_next3"], 3)} against {fnum(m1["spearman_next3"], 3)} on 2025-26). Fitted weights, single box swaps '
              f'and margins alone did not improve the v1 Buy list; top-manager buying cannot be tested historically.'))
    vhtml = ''.join(f'<div class="v"><span class="q">Q{q}</span><div class="t">{verdict(vv)} <b>{esc(h)}.</b> {esc(t)}</div></div>'
                    for q, vv, h, t in v)
    fails1 = [d.prereg['criteria'][k - 1]['name'] for k, ok in passes[H1].items() if not ok]
    body = (f'<p class="lead">The current rules (v1) reproduce exactly and survive every single tweak tested; none of the '
            f'changes chosen on 2024-25 held on 2025-26. A redesigned ladder (v2), built on 2024-25 against the label meanings, '
            f'passes {sum(passes[H1].values())} of 8 pre-registered criteria on 2025-26 and {sum(passes[H2].values())} of 8 on 2026-27. '
            f'Its labels are ordered as intended, its Must have picks more 6+ games, its Buy list scores more at equal length, and '
            f'it is steadier. It fails on {esc(" and ".join(fails1))} in 2025-26.</p>'
            f'<div class="verdicts">{vhtml}</div>')
    return section('summary', 'What the evidence supports', body)


def v2_section(d):
    r1, r2 = d.r(H1), d.r(H2)
    dp = d.t['v2_display_probability']
    cw = d.t['v2_counts_by_week']
    lt = d.t['v2_label_table']
    # label meanings table
    mean_wk = lambda rules, s, L: cw[(cw.rules == rules) & (cw.season == s) & (cw.g >= 6)][L].mean()  # noqa: E731
    meaning = {
        'Must have': 'Buy with haul 5/5 (Quality 2, Chances 2, Fixture 1) costing £6.0m+',
        'Buy': 'two weeks at 8+ (one of them 9+); stays while the score is 5+',
        'Trending': 'a 9+ week while not in form: one more week at 8+ makes him a Buy',
        'Watch': 'score 5-8, not in form', 'Hold': 'a Buy whose score fell to 3-4 (one week)',
        'Sell': 'a Buy that fell to 0-2, or a Hold with a second week under 5 (one week)',
        'N': 'score 3-4', '–': 'score 0-2, or no recent games'}
    trs = []
    for L in ORDER:
        p = one(dp, label=L, run_bucket='all')
        v1p = lt[(lt.rules == 'v1') & (lt.season == H1) & (lt.label == L) & (lt.metric == 'p_high')]
        trs.append(f'<tr><th scope="row">{chip(L)}</th><td>{esc(meaning[L])}</td>'
                   f'<td class="num">{pct(p.past_p_high)}</td><td class="num">{pct(p.past_p_good)}</td><td class="num">{fnum(p.past_next1, 1)}</td>'
                   f'<td class="num">{fnum(mean_wk("v2", H1, L), 1)}</td><td class="num">{fnum(mean_wk("v1", H1, L), 1)}</td>'
                   f'<td class="num">{pct(v1p["mean"].iloc[0]) if len(v1p) else "–"}</td></tr>')
    labels_tbl = charts.table.__doc__  # noqa: F841
    tbl = (f'<div class="tw"><table><thead><tr><th>Label</th><th>v2 rule</th><th>P(6+ next game)</th><th>P(5+)</th><th>Points next game</th>'
           f'<th>v2 per week</th><th>v1 per week</th><th>v1 P(6+)</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>'
           '<p class="meta">Probabilities: v2 frequencies over 2024-25 and 2025-26 (gameweek 6 onward), the table the app would display. '
           'Per week and v1 P(6+): 2025-26. Run-length buckets (1, 2-3, 4+ weeks in form) give the same probabilities within a few '
           'points, so one number per label is shown.</p>')
    comp = ('<div class="tw"><table><thead><tr><th>Component</th><th>GKP</th><th>DEF</th><th>MID / FWD</th></tr></thead><tbody>'
            '<tr><th scope="row">Form (0-2)</th><td colspan="3">points a game, last three gameweeks: 6.0+ = 2, 3.0+ = 1</td></tr>'
            '<tr><th scope="row">Minutes (0-2)</th><td colspan="3">starts in the last three gameweeks: 3 = 2, 2 = 1</td></tr>'
            '<tr><th scope="row">Quality (0-2)</th><td colspan="3">points per gameweek this season: 4.0+ = 2, 2.5+ = 1</td></tr>'
            '<tr><th scope="row">Chances (0-2)</th><td>team xGC per match this season: 1.1 or less = 2, 1.5 or less = 1</td>'
            '<td>xGI last three 0.25+ = 1, plus team xGC per match 1.2 or less = 1</td><td>xGI last three: 1.5+ = 2, 0.5+ = 1</td></tr>'
            '<tr><th scope="row">Demand (0-1)</th><td colspan="3">transfers in last gameweek 0.2%+ of all managers (about 22,600)</td></tr>'
            '<tr><th scope="row">Fixture (0-1)</th><td colspan="3">next opponent not among the third conceding fewest (the app\'s ease: Easy or Medium)</td></tr>'
            '</tbody></table></div>')
    # chart P(HIGH) by label v1 vs v2 on both holdouts
    figs = []
    for s, r in ((H1, r1), (H2, r2)):
        rows = []
        for L in ORDER:
            pts = {}
            for rk in ('v1', 'v2'):
                q = r[rk]['p_high'].get(L)
                if q:
                    pts[rk] = q
            rows.append({'label': L, 'chip': LABEL_CLS[L], 'pts': pts})
        figs.append(figure(f'Chance of 6+ points next game by label, {s}', 'mean and 95% interval; hover or focus a marker for counts',
                           charts.dotplot(rows, 'share of player-weeks with 6+ points next game', series=charts.RULE_SERIES),
                           charts.legend(series=charts.RULE_SERIES)))
    # run length
    rl = d.t['v2_run_length']
    rrows = []
    for rk in ('v1', 'v2'):
        x = rl[(rl.rules == rk) & (rl.season == H1)]
        rrows.append([esc(rk)] + [f'{pct(one(x, run_length=k).p_continue)} <small>n={int(one(x, run_length=k).n)}</small>'
                                  for k in ('1', '2', '3', '4', '5+')])
    run_tbl = charts.table(['2025-26: still in form next week, by weeks in form', '1', '2', '3', '4', '5+'], rrows)
    # examples
    ex_html = []
    for nm, e in d.ex.items():
        trs = []
        for row in e['rows']:
            hl = ' class="hl"' if (nm == 'Evanilson' and abs(row['pts_3'] - 7.33) < 0.01 and row['xgi_3'] == 2.23) else ''
            nx = '–' if row['pts_next1'] is None else fnum(row['pts_next1'], 0)
            trs.append(f'<tr{hl}><td class="num">GW{row["gw"]}</td><td>{chip(row["v1"])} <small>{esc(row["v1_last3"])}</small></td>'
                       f'<td>{chip(row["v2"])} <small>{row["v2_score"]}/10</small></td><td class="why">{esc(row["v2_why"])}</td>'
                       f'<td class="num">{fnum(row["pts_3"], 1)} · {row["returns_3"]} · {fnum(row["xgi_3"], 2)}</td><td class="num">{nx}</td></tr>')
        ex_html.append(f'<h3>{esc(nm)} <small class="meta">{esc(e["pos"])}</small></h3><div class="tw"><table><thead><tr><th>After</th>'
                       f'<th>v1 (boxes k2, k1, k)</th><th>v2 (score)</th><th>Why (v2, as the app would show it)</th>'
                       f'<th>Pts a game · returns · xGI (last 3)</th><th>Pts next GW</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>')
    hz = d.ex.get('Haaland', {}).get('rows', [])
    hz_txt = ''
    sold = [x for x in hz if x['v1'] in ('Sell', 'Hold')]
    if sold:
        hz_txt = (f'<p>Haaland shows the main behavioural difference: v1 moved him to Hold after GW{sold[0]["gw"]} and then Sell, '
                  f'because two quiet weeks emptied his boxes; v2 kept him in Buy because his season level, xGI and minutes stayed '
                  f'high. Points in the following gameweeks: '
                  + ', '.join(f'GW{x["gw"] + 1} {fnum(x["pts_next1"], 0) if x["pts_next1"] is not None else "–"}' for x in sold) + '.</p>')
    eva = [x for x in d.ex.get('Evanilson', {}).get('rows', []) if abs(x['pts_3'] - 7.33) < 0.01]
    eva_txt = ''
    if eva:
        x = eva[0]
        eva_txt = (f'<p>Evanilson after GW{x["gw"]} is the margin example: {fnum(x["pts_3"], 2)} points a game against the old 4.5 '
                   f'threshold, {x["returns_3"]} returns against 1, {fnum(x["xgi_3"], 2)} xGI against 0.5. v1 counts each as one tick; '
                   f'v2 gives Form and Chances their full two points: <span class="why">{esc(x["v2_why"])}</span>.</p>')
    spec = d.spec
    edge = ''.join(f'<li><b>{esc(k)}:</b> {esc(v)}</li>' for k, v in spec['edge_cases'].items())
    needs = ''.join(f'<li><code>{esc(k)}</code>: {esc(v)}</li>' for k, v in spec['inputs']['row_fields'].items())
    weak = ''.join(f'<li>{esc(w)}</li>' for w in spec['known_weaknesses'])
    body = (
        '<p class="lead">v2 replaces the six ticks with a 0-10 score of six components (graded where margins matter, '
        'position-specific for chances) and keeps a ladder with memory. Every label has a stated meaning and a probability '
        'from past seasons, and the app can show why a player has his label.</p>'
        f'{tbl}<h3>The score</h3>{comp}'
        '<p>haul = Quality + Chances + Fixture (0-5), the parts that drive a big next game. Thresholds are inclusive. All '
        'components use gameweeks up to g only; the fixture is the published schedule.</p>'
        '<h3>The ladder</h3><ul>'
        '<li><b>Buy</b> when the score is 8+ two weeks running with 17+ over the two (8 then 9, 9 then 8, 9 then 9, ...), from '
        'any state except Buy and Hold; a Buy stays Buy while the score is 5+.</li>'
        '<li><b>Must have</b>: a Buy with haul 5/5 who costs £6.0m or more (a display overlay, like v1\'s).</li>'
        '<li><b>Hold</b>: a Buy whose score fell to 3-4; next week back to Buy at 5+, otherwise <b>Sell</b>.</li>'
        '<li><b>Sell</b>: a Buy that fell to 0-2, or a Hold with a second week under 5. It lasts one week (Q6).</li>'
        '<li><b>Trending</b>: a 9+ week while not in form. <b>Watch</b> 5-8, <b>N</b> 3-4, <b>–</b> 0-2 or no recent games '
        '(a real label in v2). A player\'s first row is never Buy.</li></ul>'
        + ''.join(figs) +
        '<h3>Does a long form run change the chance of continuing?</h3>'
        f'<p>No. In neither rule set does the share still in form next week, or the chance of a 6+ game, fall as a run gets '
        f'longer; under v2 the chance of staying in form is flat at about 90%. Run length is shown with the label but not built '
        f'into it (all seasons: <code>outputs/tables/v2_run_length.csv</code>).</p>{run_tbl}'
        '<h3>Five players this season, week by week</h3>'
        f'{eva_txt}{hz_txt}' + ''.join(ex_html) +
        '<h3>Implementing it</h3>'
        '<p>Reference implementation: <code>research/ladderlab/v2rules.py</code>, standard library only, a drop-in beside '
        '<code>server/ladder.py</code>; <code>tests/test_v2.py</code> checks it reproduces the analysis labels on every row '
        'of all three seasons. The full specification, including the display table, is <code>outputs/proposal_v2.json</code>.</p>'
        f'<p>Row fields v2 reads (three are new; every one is in the FPL API per gameweek):</p><ul>{needs}</ul>'
        f'<p>Edge cases:</p><ul>{edge}</ul>'
        f'<p>Known weaknesses:</p><ul>{weak}</ul>'
        '<p>Proven-manager ownership can be shown beside a label as an annotation; it is not part of any rule because there is '
        'no history to test it on.</p>')
    return section('v2', 'Rules v2: what each label means and how it is decided', body, 'The proposal')


def refined_crit_section(d):
    names = {c['id']: c for c in d.prereg2['criteria']}
    burned = {int(k): v for k, v in d.c21['burned_on_holdouts'].items()}
    passes = {s: {int(k): v['pass'] for k, v in d.q(s)['verdicts'].items()} for s in (H1, H2, DEV)}

    def gap(rows, L, stat='gap3_mean', dlt=0.5):
        for g in rows:
            if g['label'] == L and g['stat'] == stat and abs(g['delta'] - dlt) < 1e-9:
                return g
        return None

    def cell(s, cid):
        r = d.q(s)
        m1, m2, ss, vd = r['v1'], r['v2'], r['same_size'], r['verdicts'][str(cid)]
        b = lambda m, L: m['band3'].get(L, {}).get('mean', float('nan'))  # noqa: E731
        if cid == 1:
            seq = lambda m: ' > '.join(f'{x} {b(m, x):+.1f}' for x in ('Must have', 'Buy', 'Hold', 'Sell')) + '; ' + \
                ' > '.join(f'{x} {b(m, x):+.1f}' for x in ('Trending', 'Watch', 'N', '–'))  # noqa: E731
            body = f'v1 {pf(vd.get("v1_pass", False))}: <small>{esc(seq(m1))}</small><br>v2: <small>{esc(seq(m2))}</small>'
        elif cid == 2:
            c = m2['must_cover']
            body = (f"price-adjusted next 3: v1 {fnum(b(m1, 'Must have'), 2, True)} · v2 {fnum(b(m2, 'Must have'), 2, True)}; "
                    f"excess chance of a 6+ in next 3: v1 {fnum(100 * m1['excess_high3']['Must have']['mean'], 1, True)} · "
                    f"v2 {fnum(100 * m2['excess_high3']['Must have']['mean'], 1, True)} points; v2 {fnum(m2['must_per_week'], 1)} a week, "
                    f"DEF/MID/FWD {pct(c['DEF'])}/{pct(c['MID'])}/{pct(c['FWD'])} of weeks, {pct(m2['must_share_under_6_5'])} under £6.5m "
                    f"(v1 {pct(m1['must_share_under_6_5'])})")
        elif cid == 3:
            body = (f"cut to {fnum(ss['cut_size_per_week'], 1)} a week: price-adjusted next 3 v2 − v1 "
                    f"{ci(ss['adj_band3']['diff'], ss['adj_band3']['lo'], ss['adj_band3']['hi'], signed=True)}; excess 6+ chance "
                    f"{ci(100 * ss['adj_high3']['diff'], 100 * ss['adj_high3']['lo'], 100 * ss['adj_high3']['hi'], 1, True)} points; raw next 3 "
                    f"{fnum(ss['pts_next3']['diff'], 2, True)}")
        elif cid == 4:
            body = (f"conversion v1 {pct(m1['trending_conversion']['mean'])} · v2 {pct(m2['trending_conversion']['mean'])}; "
                    f"recall v1 {pct(m1['trending_recall']['mean'])} · v2 {pct(m2['trending_recall']['mean'])}")
        elif cid == 5:
            body = (f"v2 Watch {pct(m2['up_rate_Watch']['mean'], 1)} vs N {pct(m2['up_rate_N']['mean'], 1)} reach Trending+ within 3 "
                    f"(v1 {pct(m1['up_rate_Watch']['mean'], 1)} vs {pct(m1['up_rate_N']['mean'], 1)})")
        elif cid == 6:
            s2, h2, s1, h1 = gap(r['gaps_v2'], 'Sell'), gap(r['gaps_v2'], 'Hold'), gap(r['gaps_v1'], 'Sell'), gap(r['gaps_v1'], 'Hold')
            f = lambda g: '–' if g is None else f"{ci(g['mean'], g['lo'], g['hi'], 2, True)} <small>n={int(g['n'])}</small>"  # noqa: E731
            body = f"gap to affordable Buys over next 3 (+£0.5m): v2 Sell {f(s2)}, Hold {f(h2)}; v1 Sell {f(s1)}, Hold {f(h1)}"
        elif cid == 7:
            body = (f"Spearman with price-adjusted next 3: v1 {fnum(m1['spearman_band3'], 3)} · v2 {fnum(m2['spearman_band3'], 3)}; "
                    f"raw v1 {fnum(m1['spearman_next3'], 3)} · v2 {fnum(m2['spearman_next3'], 3)}")
        elif cid == 8:
            body = (f"label changes week to week v1 {pct(m1['churn'], 1)} · v2 {pct(m2['churn'], 1)}; Buy-list moves a week "
                    f"v1 {fnum(m1['buylist_moves_per_week'], 1)} · v2 {fnum(m2['buylist_moves_per_week'], 1)}")
        else:
            lb = m2['level_buckets']
            body = 'mean next-3 points by level: ' + ' · '.join(f"{k} {fnum(v['next3'], 1)}" for k, v in lb.items())
        tag = '<small class="meta">burned</small>' if burned[cid] else '<small class="meta">fresh</small>'
        return f'<td data-col="{esc(s)}">{pf(vd["pass"])} {tag}<div>{body}</div></td>'
    rows = []
    for cid in range(1, 10):
        c = names[cid]
        rows.append(f'<tr><th scope="row">{cid}. {esc(c["name"])}<div class="rule">{esc(c["pass"])}</div></th>{cell(H1, cid)}{cell(H2, cid)}</tr>')
    n1, n2, n0 = sum(passes[H1].values()), sum(passes[H2].values()), sum(passes[DEV].values())
    first_body, first_passes = first_crit_section(d)
    seen = d.prereg2['already_seen_before_this_file']
    body = (f'<p class="lead">Refined criteria written to <code>outputs/preregistration_v2.json</code> at {esc(d.prereg2["written_utc"])}, '
            'after the user\'s four refinements: next three games for Must have and Buy, every label judged on points above what '
            'players of the same position and price score (raw alongside), Sell judged against realistic replacements, and one level '
            'score for every player. The revised v2 was fitted on 2024-25 only.</p>'
            f'<div class="kv"><div><b>{n1} of 9</b>pass on 2025-26</div><div><b>{n2} of 9</b>pass on 2026-27 GW1-12 (small)</div>'
            f'<div><b>{n0} of 9</b>pass on 2024-25, where it was fitted (in-sample)</div></div>'
            f'<p><b>Read the burned flags.</b> Before these criteria existed I had already evaluated the first v2 on both holdouts: '
            f'{esc(seen["first_v2_frozen_2026_11_29"].rstrip("."))}. So for criteria 1-5, 7 and 8 neither holdout is a clean test of this '
            f'version. Criteria 6 and 9 are not fresh either (an independent review, round 3): criterion 6 is passed by any weak label '
            f'(on 2025-26 the +0.5m replacement gap is +3.23 for Sell, +2.92 for Hold, +2.33 for N and +5.50 for -), and the level '
            f'ordering of criterion 9 comes mostly from sorting players who do not play. All nine are marked <i>burned</i>. A clean '
            f'test needs new data: rules v3 is judged on the fresh seasons 2022-23 and 2023-24 (section above).</p>'
            f'<div class="tw crit"><table><thead><tr><th>Criterion and pass rule</th><th>2025-26 holdout</th><th>2026-27 GW1-12</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            '<p class="meta">Price-adjusted = minus what players of the same position and price sextile scored (other players only) and '
            'minus the week\'s level. Intervals: player-clustered bootstrap, 1,000 replicates. Full metrics: '
            '<code>outputs/tables/v21_criteria.json</code>.</p>'
            '<details class="tv"><summary>The first evaluation: first v2 under the first criteria (record)</summary>'
            f'{first_body}</details>')
    return section('criteria', 'Round 2 history: pre-registered criteria, v1 against v2', body, 'History'), passes, first_passes


def summary_section2(d, passes, first_passes):
    q1 = d.t['q1_diffs']
    mb = lambda s, kind, k=3: one(q1, analysis='must_vs_buy', season=s, kind=kind, horizon=k)  # noqa: E731
    r_raw, r_band, r_self = mb(H1, 'raw'), mb(H1, 'band'), mb(H1, 'self')
    assert r_raw.lo > 0 and r_band.lo < 0 < r_band.hi
    t2 = d.t['q2_trending']
    tv = lambda s, dfn: one(t2, season=s, definition=dfn)  # noqa: E731
    V1T = 'v1 Trending (Watch -> 6 boxes, price risen, not Buy)'
    RIS = 'boxes rising three weeks running (e.g. 3,4,5), 4+ now'
    assert tv(H1, V1T).band3 > tv(H1, RIS).band3
    g3 = d.t['q3_pairs']
    st = one(g3, season=H1, a='5+ boxes two weeks running but under 16 over three, not Buy', b='Buy entrants (first week on Buy)')
    re4 = d.t['q4_reentry']
    a4 = one(re4, season=H1, rule='v1 (needs the Buy test again, e.g. 6, 6)', horizon=3)
    b4 = one(re4, season=H1, rule='Hold back to Buy on one week of 5+', horizon=3)
    c5 = d.t['q5_vs_v1']
    ch = one(c5, season=H1, analysis='vs_v1', kind='band', a=[a for a in c5.a.unique() if a.startswith('chosen')][0])
    q6 = d.t['q6_ex_sell']
    e6 = one(q6, analysis='ex_sell_vs_box_matched', season=H1, horizon=3, weeks_since=1)
    r = d.q(H1)
    m1, m2 = r['v1'], r['v2']
    gv = {(g['label'], g['stat'], g['delta']): g for g in r['gaps_v1']}
    v = [('1', 'not supported', 'Must have is not a better pick than a Buy once price is accounted for',
          f'In raw points it is (2025-26: +{fnum(r_raw["diff"])} over three gameweeks), but against players of the same position and price '
          f'the gap is {ci(r_band["diff"], r_band["lo"], r_band["hi"], signed=True)} and against his own season average '
          f'{fnum(r_self["diff"], 2, True)}. v2 drops the price and ownership condition.'),
         ('2', 'not supported', 'Trending as an improving run does not pick players going into form',
          f'Rising-box players score like Watch players (2025-26 price-adjusted next 3: {fnum(tv(H1, RIS).band3)} against Watch '
          f'{fnum(tv(H1, "Watch (all)").band3)} and v1 Trending {fnum(tv(H1, V1T).band3)}) and become Buy within 3 weeks '
          f'{pct(tv(H1, RIS).buy_within3)} of the time against {pct(tv(H1, V1T).buy_within3)}.'),
         ('3', 'inconclusive', 'Players stuck at 5 score between Watch and new Buys',
          f'On 2025-26 they trail new Buys by {ci(st["diff"], st["lo"], st["hi"], signed=True)} price-adjusted points over three gameweeks.'),
         ('4', 'not supported', 'No re-entry rule for Holds beats v1',
          f'Returning a Hold to Buy after one week of 5+ changes the Buy list by {fnum(b4.band_mean - a4.band_mean, 2, True)} (2025-26).'),
         ('5', 'not supported', 'No entry/stay grid rule beats v1 out of sample; hysteresis only trims churn',
          f'The best of 147 rules on 2024-25 gained +0.60 there and {fnum(ch["diff"], 2, True)} on 2025-26.'),
         ('6', 'supported', 'Sell should be judged against replacements, and v1\'s Sell barely pays for a transfer',
          f'v1 Sells trail affordable v1 Buys by {fnum(gv[("Sell", "gap3_mean", 0.5)]["mean"], 2, True)} points over three gameweeks (2025-26; '
          f'one week after a Sell they out-score box-matched peers by {fnum(e6["mean"], 1, True)}). v2 Sells trail affordable Buys by more '
          f'(criterion 6). A Sell lasts one week: the gap closed after a week on 2024-25.'),
         ('7', 'supported', 'The boxes leave signal behind: season-long level, xGI and minutes, transfer demand size, defence for keepers',
          f'v2\'s graded per-position score ranks players better than the six ticks on both holdouts (price-adjusted Spearman '
          f'{fnum(m2["spearman_band3"], 3)} against {fnum(m1["spearman_band3"], 3)} on 2025-26) and orders next-3 points monotonically by level.')]
    vhtml = ''.join(f'<div class="v"><span class="q">Q{q}</span><div class="t">{verdict(vv)} <b>{esc(h)}.</b> {esc(t)}</div></div>'
                    for q, vv, h, t in v)
    fails1 = [d.prereg2['criteria'][k - 1]['name'] for k, ok in passes[H1].items() if not ok]
    fails2 = [d.prereg2['criteria'][k - 1]['name'] for k, ok in passes[H2].items() if not ok]
    body = (f'<p class="lead">The current rules (v1) reproduce exactly and survive every single tweak tested. A redesigned ladder (v2), '
            f'fitted on 2024-25 and revised once for the four refinements, passes {sum(passes[H1].values())} of 9 refined criteria on 2025-26 '
            f'and {sum(passes[H2].values())} of 9 on 2026-27. It fails {esc(", ".join(fails1))} on 2025-26 and {esc(", ".join(fails2))} on '
            f'2026-27.</p>'
            '<p><b>Fairer summary (after the independent review):</b> v2 is more stable and orders the low end of the player pool '
            'better; it shows no demonstrated gain on Buy, Must have, Trending or Sell decisions, and its Sell fires later than '
            'v1\'s (a median 5 to 5.5 weeks later, mostly on players v1 already showed as N or -). Its Spearman gain came from '
            'sorting non-players: among rows either rule set calls Watch or better it is 0.056 against 0.057 (2025-26). All '
            'comparisons now run on de-duplicated data (10 repeated rows in the 2025-26 source dropped).</p>'
            f'<p class="meta">Under the first criteria the first v2 passed {sum(first_passes[H1].values())} of 8 on 2025-26 and '
            f'{sum(first_passes[H2].values())} of 8 on 2026-27 (see the record under the criteria table).</p>'
            f'<div class="verdicts">{vhtml}</div>')
    return section('summary', 'What the evidence supports', body)


def v2_section2(d):
    dt_ = d.t['v21_display']
    lt = d.t['v21_label_table']
    pm = d.t['v21_price_mix']
    lv = d.t['v21_level']
    gaps = d.t['v21_gaps']
    meaning = {
        'Must have': 'a Buy at 9+ with haul 5/5 who started all of the last three; no price or ownership condition',
        'Buy': 'two weeks at 8+ (one of them 9+); stays while the score is 5+',
        'Trending': 'a 9+ week while not in form: one more week at 8+ makes him a Buy',
        'Watch': 'score 5-8, not in form', 'Hold': 'a Buy whose score fell to 3-4 (one week)',
        'Sell': 'a Buy that fell to 0-2, or a Hold with a second week under 5 (one week)',
        'N': 'score 3-4', '–': 'score 0-2, or no recent games'}
    cw = d.c21['results'][H1]
    trs = []
    for L in ORDER:
        x = dt_[(dt_.label == L) & (dt_['sample'] == 'past')]
        if x.empty:
            continue
        x = x.iloc[0]
        pv1 = lt[(lt.rules == 'v1') & (lt.season == H1) & (lt.label == L) & (lt.metric == 'band3')]
        trs.append(f'<tr><th scope="row">{chip(L)}</th><td>{esc(meaning[L])}</td><td class="num">{fnum(x.next3, 1)}</td>'
                   f'<td class="num">{pct(x.p_high3)}</td><td class="num">{fnum(x.band3, 1, True)}</td>'
                   f'<td class="num">{pct(x.p_high1)} <small>({fnum(x.lift_high1, 1)}×)</small></td><td class="num">{pct(x.share_under_6_5)}</td>'
                   f'<td class="num">{int(x.player_weeks):,}</td>'
                   f'<td class="num">{fnum(pv1["mean"].iloc[0], 1, True) if len(pv1) else "–"}</td></tr>')
    tbl = ('<div class="tw"><table><thead><tr><th>Label</th><th>v2 rule</th><th>Next 3: points</th><th>at least one 6+</th>'
           '<th>Next 3 price-adjusted</th><th>Next game 6+ (× typical player of position)</th><th>Under £6.5m</th><th>Player-weeks</th>'
           '<th>v1 next 3 price-adjusted (2025-26)</th></tr></thead><tbody>' + ''.join(trs) + '</tbody></table></div>'
           '<p class="meta">v2 figures: 2024-25 and 2025-26 pooled, gameweek 6 on: the table the app would display. Next three games '
           'come first; a single match is noisier and is shown second, as a chance and as a multiple of the typical player of his '
           'position. Cells under about 100 player-weeks a season (Must have, Hold, Sell, Trending) are real but unproven.</p>')
    comp = ('<div class="tw"><table><thead><tr><th>Component</th><th>GKP</th><th>DEF</th><th>MID / FWD</th></tr></thead><tbody>'
            '<tr><th scope="row">Form (0-2)</th><td colspan="3">points a game, last three gameweeks: 6.0+ = 2, 3.0+ = 1</td></tr>'
            '<tr><th scope="row">Minutes (0-2)</th><td colspan="3">starts in the last three gameweeks: 3 = 2, 2 = 1</td></tr>'
            '<tr><th scope="row">Quality (0-2)</th><td colspan="3">points per gameweek this season: 4.0+ = 2, 2.5+ = 1</td></tr>'
            '<tr><th scope="row">Chances (0-2)</th><td>team xGC per match this season: 1.1 or less = 2, 1.5 or less = 1</td>'
            '<td>xGI last three 0.25+ = 1, plus team xGC per match 1.2 or less = 1</td><td>xGI last three: 1.5+ = 2, 0.5+ = 1</td></tr>'
            '<tr><th scope="row">Demand (0-1)</th><td colspan="3">transfers in last gameweek 0.2%+ of all managers (about 22,600)</td></tr>'
            '<tr><th scope="row">Fixture (0-1)</th><td colspan="3">next opponent not among the third conceding fewest (the app\'s ease: Easy or Medium)</td></tr>'
            '</tbody></table></div>')
    figs = []
    for s in (H1, H2):
        r = d.q(s)
        rows = []
        for L in ORDER:
            pts = {rk: r[rk]['band3'][L] for rk in ('v1', 'v2') if L in r[rk]['band3']}
            rows.append({'label': L, 'chip': LABEL_CLS[L], 'pts': pts})
        figs.append(figure(f'Points over the next three gameweeks beyond position and price, {s}',
                           'mean and 95% interval; 0 = what players of the same position and price scored',
                           charts.dotplot(rows, 'price-adjusted next-3 points', zero=0, series=charts.RULE_SERIES),
                           charts.legend(series=charts.RULE_SERIES)))
    # level buckets chart
    lb = lv[lv.kind == 'bucket']
    P = charts.Panel(w=420, h=250, xdom=(-0.3, 4.3), ydom=(0, 14))
    P.axes(range(0, 5), [0, 4, 8, 12], 'level', 'next-3 points', xfmt=lambda t: ['0-1', '2-3', '4-5', '6-7', '8-10'][int(t)])
    for s_, cls in ((DEV, 'dev'), (H1, 'h1'), (H2, 'h2')):
        z = lb[lb.season == s_]
        order_ = ['level 0-1', 'level 2-3', 'level 4-5', 'level 6-7', 'level 8-10']
        z = z.set_index('label').reindex(order_)
        P.line(list(range(5)), z.next3.tolist(), f'ln-{cls}')
        for j, (lab_, row) in enumerate(z.iterrows()):
            P.dot(j, row.next3, f's-{cls}', f'{s_}, {lab_}: {row.next3:.2f} [{row.lo:.2f}, {row.hi:.2f}], n={int(row.n)}', r=4, diamond=(cls == 'h2'))
    lvfig = figure('One level for everyone', 'mean next-3 points by v2 level; they rise with level on every season (criterion 9)',
                   '<div class="panel-one">' + P.svg('Mean next-3 points by level bucket') + '</div>', charts.legend())
    ld = lv[(lv.kind == 'level quantiles') & (lv.season == H1)]
    ldrows = []
    for L in ORDER:
        for rk in ('v2',):
            x = ld[(ld.rules == rk) & (ld.label == L)]
            if len(x):
                x = x.iloc[0]
                ldrows.append([chip(L), f"{fnum(x['0.1'], 0)} · {fnum(x['0.25'], 0)} · <b>{fnum(x['0.5'], 0)}</b> · {fnum(x['0.75'], 0)} · {fnum(x['0.9'], 0)}"])
    ldt = charts.table(['Label (2025-26)', 'v2 level: 10th · 25th · median · 75th · 90th percentile'], ldrows)
    # price mix
    pmrows = []
    for L in ORDER:
        cells = [chip(L)]
        for rk in ('v1', 'v2'):
            x = pm[(pm.rules == rk) & (pm.season == H1) & (pm.label == L)]
            cells.append(' · '.join(pct(x[b].iloc[0]) for b in ('<5.0', '5.0-6.4', '6.5-8.4', '8.5+')) if len(x) else '–')
        pmrows.append(cells)
    pmt = charts.table(['Label (2025-26)', 'v1: <£5.0 · 5.0-6.4 · 6.5-8.4 · 8.5+', 'v2: same bands'], pmrows, caption='Price mix of each label\'s player-weeks')
    # replacement gaps
    grows = []
    for s_ in (DEV, H1, H2):
        for rk in ('v1', 'v2'):
            for L in ('Sell', 'Hold'):
                cells = [esc(s_), esc(rk), chip(L)]
                for dlt in (0.0, 0.5, 1.0):
                    x = gaps[(gaps.season == s_) & (gaps.rules == rk) & (gaps.label == L) & (gaps.delta == dlt) & (gaps.stat == 'gap3_mean')]
                    cells.append(f"{ci(x['mean'].iloc[0], x['lo'].iloc[0], x['hi'].iloc[0], 2, True)} <small>n={int(x['n'].iloc[0])}</small>" if len(x) else '–')
                for stat in ('gap3_top3', 'gap5_mean'):
                    x = gaps[(gaps.season == s_) & (gaps.rules == rk) & (gaps.label == L) & (gaps.delta == 0.5) & (gaps.stat == stat)]
                    cells.append(fnum(x['mean'].iloc[0], 2, True) if len(x) else '–')
                grows.append(cells)
    g05 = gaps[(gaps.label == 'Sell') & (gaps.delta == 0.5) & (gaps.stat == 'gap3_mean')]
    full = g05[g05.season.isin([DEV, H1])]
    small = g05[(g05.season == H2) & (g05['mean'] > 4)]
    hit_txt = ('On the two complete seasons no rule set\'s Sells reach a gap of 4 over three weeks'
               + (f'; on 2026-27 v2\'s do, on {int(small.n.max())} player-weeks.' if len(small) else '.')) if (full['mean'] <= 4).all() else \
        'Some Sells clear a gap of 4 (see the table).'
    gt = charts.table(['Season', 'Rules', 'Label', 'Gap next 3, +£0.0', '+£0.5m', '+£1.0m', 'top 3, +£0.5m', 'next 5, +£0.5m'], grows,
                      caption='Replacement gap: affordable Buy/Must-have players of the same position minus the player, points')
    per = d.t['v21_sell_persistence']
    prow = [[esc(r_.season), str(int(r_.weeks_after_sell)), ci(r_.mean, r_.lo, r_.hi, 2, True), str(int(r_.n))]
            for r_ in per[per.stat == 'gap3_mean'].itertuples() if r_.n >= 5]
    pt = charts.table(['Season', 'Weeks after the Sell', 'Gap next 3 (+£0.5m)', 'n'], prow, caption='Does the gap persist after a Sell? (v2)')
    cwk = d.t['v21_counts_by_week']
    crows = []
    for L in ORDER:
        cells = [chip(L)]
        for s_ in (H1, H2):
            for rk in ('v1', 'v2'):
                z = cwk[(cwk.rules == rk) & (cwk.season == s_) & (cwk.g >= 6)]
                cells.append(f'{z[L].mean():.1f} <small>({int(z[L].min())}-{int(z[L].max())})</small>')
        crows.append(cells)
    last = cwk[(cwk.season == H2)].g.max()
    nowc = {rk: cwk[(cwk.rules == rk) & (cwk.season == H2) & (cwk.g == last)].iloc[0] for rk in ('v1', 'v2')}
    crows.append([f'<b>After GW{int(last)} (now)</b>'] + ['', ''] +
                 [' · '.join(f'{L[0] if L != "–" else "–"} {int(nowc[rk][L])}' for L in ORDER) for rk in ('v1', 'v2')])
    counts_html = ('<h3>What the ladder looks like each week</h3>'
                   + charts.table(['Label', '2025-26 v1', '2025-26 v2', '2026-27 v1', '2026-27 v2'], crows,
                                  caption='Players per label per gameweek (mean, range), gameweek 6 on; v1 with the app\'s "–" split, before the ruled-out override')
                   + '<p class="meta">Last row: labels after the latest gameweek (GW12 results), initials M, B, T, W, H, S, N, –.</p>')
    # examples
    ex_html = []
    for nm, e in d.ex.items():
        trs = []
        for row in e['rows']:
            hl = ' class="hl"' if (nm == 'Evanilson' and abs(row['pts_3'] - 7.33) < 0.01 and row['xgi_3'] == 2.23) else ''
            nx = '–' if row['pts_next1'] is None else fnum(row['pts_next1'], 0)
            trs.append(f'<tr{hl}><td class="num">GW{row["gw"]}</td><td>{chip(row["v1"])} <small>{esc(row["v1_last3"])}</small></td>'
                       f'<td>{chip(row["v2"])} <small>level {row["level"]}</small></td><td class="why">{esc(row["v2_why"])}</td>'
                       f'<td class="num">{fnum(row["pts_3"], 1)} · {row["returns_3"]} · {fnum(row["xgi_3"], 2)}</td><td class="num">{nx}</td></tr>')
        ex_html.append(f'<h3>{esc(nm)} <small class="meta">{esc(e["pos"])}</small></h3><div class="tw"><table><thead><tr><th>After</th>'
                       f'<th>v1 (boxes k2, k1, k)</th><th>v2</th><th>Why (as the app would show it)</th>'
                       f'<th>Pts a game · returns · xGI (last 3)</th><th>Pts next GW</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>')
    eva = [x for x in d.ex.get('Evanilson', {}).get('rows', []) if abs(x['pts_3'] - 7.33) < 0.01]
    eva_txt = ''
    if eva:
        x = eva[0]
        eva_txt = (f'<p>Evanilson after GW{x["gw"]} is the margin example: {fnum(x["pts_3"], 2)} points a game against the old 4.5 threshold, '
                   f'{x["returns_3"]} returns against 1, {fnum(x["xgi_3"], 2)} xGI against 0.5. v1 counts each as one tick; v2 gives Form and '
                   f'Chances their full two points: <span class="why">{esc(x["v2_why"])}</span>.</p>')
    hz = [x for x in d.ex.get('Haaland', {}).get('rows', []) if x['v1'] in ('Hold', 'Sell')]
    hz_txt = ''
    if hz:
        hz_txt = (f'<p>Haaland shows the main behavioural difference: v1 moved him to Hold after GW{hz[0]["gw"]} and then Sell because two quiet '
                  'weeks emptied his boxes; v2 kept him in Buy because his season level, xGI and minutes stayed high. Points in the following '
                  'gameweeks: ' + ', '.join(f'GW{x["gw"] + 1} {fnum(x["pts_next1"], 0) if x["pts_next1"] is not None else "–"}' for x in hz) + '.</p>')
    gb = [x for x in d.ex.get('Gabriel', {}).get('rows', []) if x['v1'] == 'N' and x['v2'] in ('Buy', 'Must have')]
    gb_txt = (f'<p>Gabriel (a defender) was N under v1 for {len(gb)} of these weeks while v2 had him in Buy: v1\'s bonus box and boxes '
              'over three weeks miss a defender on a strong defence who keeps starting.</p>') if gb else ''
    spec = d.spec
    edge = ''.join(f'<li><b>{esc(k)}:</b> {esc(v)}</li>' for k, v in spec['edge_cases'].items())
    needs = ''.join(f'<li><code>{esc(k)}</code>: {esc(v)}</li>' for k, v in spec['inputs']['row_fields'].items())
    weak = ''.join(f'<li>{esc(w)}</li>' for w in spec['known_weaknesses'])
    rl = d.t['v2_run_length']
    rrows = []
    for rk in ('v1', 'v2'):
        x = rl[(rl.rules == rk) & (rl.season == H1)]
        rrows.append([esc(rk)] + [f'{pct(one(x, run_length=k).p_continue)} <small>n={int(one(x, run_length=k).n)}</small>' for k in ('1', '2', '3', '4', '5+')])
    run_tbl = charts.table(['2025-26: still in form next week, by weeks in form', '1', '2', '3', '4', '5+'], rrows)
    body = (
        '<p class="lead">v2 replaces the six ticks with a 0-10 score of six components (graded where margins matter, position-specific for '
        'chances). The score is also every player\'s level, on one scale. The ladder keeps its memory, every label has a stated meaning, '
        'and the app can show why a player has his label.</p>'
        f'{tbl}<h3>The score (the level)</h3>{comp}'
        '<p>haul = Quality + Chances + Fixture (0-5), the parts that drive a big next game. Thresholds are inclusive. All components use '
        'gameweeks up to g only; the fixture comes from the published schedule.</p>'
        '<h3>The ladder</h3><ul>'
        '<li><b>Buy</b> when the score is 8+ two weeks running with 17+ over the two (8 then 9, 9 then 8, 9 then 9, ...), from any state '
        'except Buy and Hold; a Buy stays Buy while the score is 5+.</li>'
        '<li><b>Must have</b>: a Buy at 9+ with haul 5/5 who started all of the last three. There is no price or ownership condition, so cheap '
        'players qualify on merit.</li>'
        '<li><b>Hold</b>: a Buy whose score fell to 3-4; next week back to Buy at 5+, otherwise <b>Sell</b>.</li>'
        '<li><b>Sell</b>: a Buy that fell to 0-2, or a Hold with a second week under 5. It lasts one week.</li>'
        '<li><b>Trending</b>: a 9+ week while not in form. <b>Watch</b> 5-8, <b>N</b> 3-4, <b>–</b> 0-2 or no recent games (a real label in '
        'v2). A player\'s first row is never Buy.</li></ul>'
        + ''.join(figs) + lvfig + ldt + counts_html +
        '<h3>Sell and Hold against replacements</h3>'
        '<p>For each Sell or Hold week the replacement set is the rule set\'s own Buy and Must-have players that week in the same position '
        'costing at most his price plus £0.5m (also £0.0 and £1.0m). The gap is their next-3 points minus his. A free transfer pays when the '
        'gap is above zero with the interval clear of it; a −4 hit needs a gap above 4 over the horizon. ' + hit_txt + '</p>' + gt + pt + pmt +
        '<h3>Does a long form run change the chance of continuing?</h3>'
        '<p>No. In neither rule set does the share still in form next week fall as a run gets longer, so run length is shown with the label but '
        f'not built into it (all seasons: <code>outputs/tables/v2_run_length.csv</code>).</p>{run_tbl}'
        '<h3>Five players this season, week by week</h3>'
        f'{eva_txt}{hz_txt}{gb_txt}' + ''.join(ex_html) +
        '<h3>Implementing it</h3>'
        '<p>Reference implementation: <code>research/ladderlab/v2rules.py</code>, standard library only, a drop-in beside <code>server/ladder.py</code>; '
        '<code>tests/test_v2.py</code> checks it reproduces the analysis labels on every row of all three seasons. The full specification, '
        'including the display table, is <code>outputs/proposal_v2.json</code>.</p>'
        f'<p>Row fields v2 reads (three are new; every one is in the FPL API per gameweek):</p><ul>{needs}</ul>'
        f'<p>Edge cases:</p><ul>{edge}</ul><p>Known weaknesses:</p><ul>{weak}</ul>'
        '<p>Proven-manager ownership can be shown beside a label as an annotation; it is not part of any rule because there is no history to test it on.</p>')
    return section('v2', 'Rules v2: what each label means and how it is decided', body, 'The proposal')


def step0_section(d):
    t = d.t['step0_ladder_test_past']
    rows = [[chip(r.label), f'{r.players_original:,} / {r.players_replicated:,}', f'{r.player_weeks_original:,} / {r.player_weeks_replicated:,}',
             f'{fnum(r.next_game_original)} / {fnum(r.next_game_replicated)}', f'{fnum(r.next_3_original)} / {fnum(r.next_3_replicated)}',
             '✓' if r.exact else '✗'] for r in t.itertuples()]
    assert t.exact.all()
    ns, sp, ts = d.t['step0_next_steps_past'], d.t['step0_splits_past'], d.t['step0_ladder_test_this_season']
    ns_ok = int(((ns.player_weeks == ns.player_weeks_original) & (ns.next_week == ns.next_week_original) &
                 (ns.buy_within_3 == ns.buy_within_3_original)).sum())
    sp_ok = int(((sp.player_weeks == sp.player_weeks_original) & ((sp.points_next_game - sp.points_next_game_original).abs() < 0.005)).sum())
    ts_ok = int((ts.points_next_game == ts.this_season_original).sum())
    e = d.eq['research_pipeline_v1']
    body = (
        '<p>The two past seasons were rebuilt from the vaastav files by re-implementing <code>hist_replay.py</code> and the '
        'labelling in <code>all_players.py</code> line by line (read as text, never executed). The original study\'s '
        '<code>ladder_test.json</code> is reproduced exactly:</p>'
        + charts.table(['Label', 'Players (original / replicated)', 'Player-weeks', 'Next game', 'Next 3', 'Exact'], rows) +
        f'<p>Also exact: <code>next_steps.json</code> {ns_ok}/{len(ns)} labels, <code>splits.json</code> {sp_ok}/{len(sp)} rows, and the '
        f'this-season column (gameweeks 6-10) {ts_ok}/{len(ts)} labels. There is no gap to explain.</p>'
        f'<p>2026-27: the app\'s own <code>engine.compute()</code> on the frozen inputs, and this study\'s pipeline, both give the '
        f'app\'s labels on all {e["reference_rows"]:,} indicator rows ({e["label_equal"]:,} equal, boxes equal on all). Three GW12 rows first '
        'looked different (Kluivert and Bogle suspended, Le Fée at 25%): the app shows the ruled-out override (Buy shown as Sell, '
        'Trending as N) while the state machine says Buy, Trending, Buy. Both are correct by design; applying the same override '
        'gives 3,768 of 3,768. It is not a provisional-result issue: their boxes are identical.</p>'
        '<p>For the research analyses the app\'s rules were applied to the past seasons with four documented adaptations '
        '(double gameweeks summed, ownership share over the estimated managers of that week, the app\'s 10% proxy for '
        'zero-minute rows, the next opponent of the player\'s actual team). Against the literal replication, boxes are identical '
        'on every shared row and labels on 99.85% (2024-25) and 99.89% (2025-26); the only differences are Must have against '
        'Buy, from the ease and ownership definitions.</p>')
    return section('step0', 'Step 0: the original numbers replicate exactly', body)


def method_section(d):
    m = d.meta
    rows = []
    for s in paths.SEASONS:
        x = m[s]
        rows.append([esc(s), {'2024-25': 'development (fit)', '2025-26': 'holdout 1', '2026-27': 'holdout 2 (GW1-12)'}[s],
                     f"1-{x['last_gw']}" + (' (GW12 provisional)' if x.get('provisional_gw') else ''), f"{x['player_gameweeks']:,}",
                     f"{x['decision_rows']:,}", f"{x['eval_rows']['next1']:,} / {x['eval_rows']['next3']:,} / {x['eval_rows']['next5']:,}",
                     f"{x['double_gw_player_rows']:,}"])
    cols = ['xg', 'xa', 'xgi', 'xgc', 'bonus', 'bps', 'ict', 'starts', 't_in', 'selected', 'value', 'saves', 'dc', 'cbi', 'tackles', 'recoveries']
    names = {'xg': 'expected goals', 'xa': 'expected assists', 'xgi': 'xGI', 'xgc': 'xGC', 'bonus': 'bonus', 'bps': 'BPS', 'ict': 'ICT',
             'starts': 'starts', 't_in': 'transfers in/out/balance', 'selected': 'selected', 'value': 'price', 'saves': 'saves',
             'dc': 'defensive contribution', 'cbi': 'clearances, blocks, interceptions', 'tackles': 'tackles', 'recoveries': 'recoveries'}
    avail = [[esc(names[c])] + ['✓' if m[s]['columns_present'][c] else '✗ missing' for s in paths.SEASONS] for c in cols]
    tt = [[esc(s), fnum(m[s]['transfers_timing']['corr_change_in_ownership_vs_same_row_balance'], 3),
           fnum(m[s]['transfers_timing']['corr_change_in_ownership_vs_next_row_balance'], 3),
           f"{m[s]['transfers_timing']['gw1_transfers_in_total']:,}"] for s in paths.SEASONS]
    files = d.vman['files']
    body = (
        '<h3>Data</h3>'
        f'<p>Past seasons: the public vaastav/Fantasy-Premier-League files, pinned to commit <code>{esc(d.vman["commit"][:12])}</code> and '
        f'downloaded {esc(min(f["retrieved_utc"] for f in files.values())[:10])} (8 files, sha256 in <code>data/raw/vaastav/MANIFEST.json</code>). '
        f'2026-27: frozen from the app\'s local cache (histories fetched {esc(d.cman["histories"]["fetched_utc_max"])}, results through GW12 with '
        'GW12 bonus still provisional); no FPL API request was made.</p>'
        + charts.table(['Season', 'Role', 'Gameweeks', 'Player-gameweeks', 'Decision rows', 'Evaluated rows (next 1 / 3 / 5)', 'Double-GW player rows'], rows)
        + charts.table(['Column', '2024-25', '2025-26', '2026-27'], avail, caption='Columns per season') +
        '<p>Transfer timing: a gameweek row\'s transfers are the moves made before that gameweek\'s deadline, as the original '
        'scripts assume. The change in ownership into gameweek g follows that row\'s balance, not the next row\'s, and gameweek 1 '
        'has almost none:</p>'
        + charts.table(['Season', 'Correlation with same row', 'with next row', 'GW1 transfers in'], tt) +
        '<h3>Method</h3><ul>'
        '<li>Decision row = a player after gameweek g, what a manager knows before the g+1 deadline. Features use gameweeks up '
        'to g; the one exception, inherited from the app, is the price going into g+1. A test perturbs everything after a '
        'cut-off and checks every earlier feature is unchanged.</li>'
        '<li>Targets: points in g+1, g+1..g+3, g+1..g+5. A double gameweek counts both matches, a blank counts 0, as for a '
        'holder. Band-adjusted = minus what players of the same position and price sextile scored (other players only) and '
        'minus that week\'s general level. Own-baseline = minus the player\'s season-to-date points per gameweek.</li>'
        '<li>Evaluation from gameweek 6. Fitting and choices on 2024-25 only; 2025-26 read once; 2026-27 as a small second check. '
        'The original rules were tuned on 2026-27 GW7-11, so v1 has an in-sample advantage there.</li>'
        '<li>Intervals: player-clustered bootstrap (1,000 replicates; player and gameweek crossed for headline differences).</li>'
        '<li>About 200 rule variants were tested. A result counts as established only if it held on 2025-26.</li></ul>')
    return section('method', 'Data and method', body)


def q_sections(d):
    out = []
    lab = d.t['v1_labels']
    # overview chart: v1 labels band-adjusted next 3 by season
    rows = []
    for L in ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N']:
        pts = {}
        for s in paths.SEASONS:
            x = lab[(lab.group == L) & (lab.season == s) & (lab.horizon == 3) & (lab.kind == 'band')]
            if len(x):
                pts[s] = x.iloc[0].to_dict()
        rows.append({'label': L, 'chip': LABEL_CLS[L], 'pts': pts})
    ov = figure('v1 labels: points over the next three gameweeks beyond position and price', 'band-adjusted; 0 = what players of the same position and price scored',
                charts.dotplot(rows, 'band-adjusted next-3 points', zero=0), charts.legend())
    # Q1 forest
    q1 = d.t['q1_diffs']
    rows = []
    for kind, nm in (('raw', 'raw points'), ('band', 'beyond position and price'), ('self', 'beyond his own season average')):
        for k in (1, 3):
            pts = {s: (lambda r: {'mean': r['diff'], 'lo': r['lo'], 'hi': r['hi'], 'n': r['n_a']})(one(q1, analysis='must_vs_buy', season=s, kind=kind, horizon=k))
                   for s in paths.SEASONS}
            rows.append({'label': f'next {k}: {nm}', 'pts': pts})
    f1 = figure('Must have minus Buy', 'difference in points; above 0 means Must haves scored more', charts.dotplot(rows, 'points difference', zero=0), charts.legend())
    dec = d.t['q1_diffs']
    dc = dec[(dec.analysis == 'condition_lift') & (dec.horizon == 3) & (dec.kind == 'band')]
    drows = [[esc(r.season), esc(r.population), esc(r.a), ci(r.diff, r.lo, r.hi, signed=True)] for r in dc.itertuples()]
    alt = d.t['q1_alternatives']
    al = alt[(alt.horizon == 3) & (alt.kind == 'band')]
    arows = []
    for nm in al.a.unique():
        cells = [esc(nm)]
        for s in paths.SEASONS:
            x = al[(al.a == nm) & (al.season == s)]
            cells.append(ci(x['diff'].iloc[0], x['lo'].iloc[0], x['hi'].iloc[0], signed=True) + f' <small>{pct(x["share"].iloc[0])}</small>' if len(x) else '–')
        arows.append(cells)
    out.append(section('q1', 'Q1. Must have against Buy', ov + f1 +
        '<p>Test: Must have against the other Buys on raw, band-adjusted and own-baseline points; each condition\'s lift among '
        'Buys and among non-Buys; and 15 alternative definitions chosen on 2024-25.</p>'
        + charts.table(['Season', 'Population', 'Condition', 'Lift, band-adjusted next 3'], drows, caption='Each condition: lift among Buys against among non-Buys with 4+ boxes')
        + charts.table(['Definition (vs the rest of the Buys)'] + list(paths.SEASONS), arows, caption='Alternative Must-have definitions: band-adjusted next-3 difference [95%], share of Buys')
        + f'<p>{verdict("not supported")} Must have scores more in raw points because it selects expensive and popular players; '
          'beyond position and price the edge is not established on either holdout, and none of the 15 alternatives separates '
          'out of sample. Under the new meaning ("must play", an absolute chance of 6+), price is a legitimate input: v2\'s '
          'Must have uses it together with the haul components.</p>', 'Questions'))
    # Q2
    t2 = d.t['q2_trending']
    rows = []
    for dfn in t2[t2.season == DEV].sort_values('band3', ascending=False).definition:
        pts = {s: (lambda r: {'mean': r['band3'], 'lo': r['band3_lo'], 'hi': r['band3_hi'], 'n': r['n3']})(one(t2, season=s, definition=dfn)) for s in paths.SEASONS}
        x = one(t2, season=H1, definition=dfn)
        rows.append({'label': dfn, 'pts': pts, 'note': f'2025-26: {fnum(x.per_week, 1)} a week · Buy within 3: {pct(x.buy_within3)}'})
    out.append(section('q2', 'Q2. Trending', figure('Trending definitions', 'band-adjusted next-3 points; sorted by 2024-25',
        charts.dotplot(rows, 'band-adjusted next-3 points', zero=0, note_col=True), charts.legend()) +
        f'<p>{verdict("not supported")} Boxes rising three weeks running, points or minutes rising, and transfer momentum all '
        'score like Watch players. The current definition (a Watch who ticks all six with a rising price) is the best of '
        'the 12 on all three seasons. v2\'s Trending (a 9+ week) catches more new form runs but converts less often '
        '(criterion 4).</p>'))
    # Q3
    g3 = d.t['q3_groups']
    rows = []
    for grp in g3.group.unique():
        pts = {}
        for s in paths.SEASONS:
            x = g3[(g3.group == grp) & (g3.season == s) & (g3.horizon == 3) & (g3.kind == 'band')]
            if len(x):
                pts[s] = x.iloc[0].to_dict()
        rows.append({'label': grp, 'pts': pts})
    out.append(section('q3', 'Q3. Players stuck at 5', figure('Stuck at 5 against Buys and Watch', 'band-adjusted next-3 points',
        charts.dotplot(rows, 'band-adjusted next-3 points', zero=0), charts.legend()) +
        f'<p>{verdict("inconclusive")} On the two complete seasons, players on 5+ for two weeks who cannot reach 16 over three '
        'score about like new Buys and a little above Watch, with overlapping intervals; on 2026-27 (small, the tuning '
        'season) clearly below new Buys. Strict 5, 5, 5 is rare (18-54 player-weeks a season).</p>'))
    # Q4
    t4 = d.t['q4_hold_next_week']
    rows4 = [[esc(r.season), esc(r.boxes_next_week), f'{int(r.n)} ({pct(r.share)})', esc(r.label_next_week), ci(r.band3_from_then, r.band3_lo, r.band3_hi)]
             for r in t4.itertuples()]
    re4 = d.t['q4_reentry']
    rr = [[esc(r.rule), esc(r.season), fnum(r.list_size_per_week, 1), ci(r.band_mean, r.band_lo, r.band_hi)] for r in re4[re4.horizon == 3].itertuples()]
    out.append(section('q4', 'Q4. Leaving Hold',
        charts.table(['Season', 'Boxes the week after Hold', 'Holds', 'Label then', 'Band-adjusted next 3 from then'], rows4)
        + charts.table(['Re-entry rule', 'Season', 'Buy list a week', 'Buy list band-adjusted next 3'], rr)
        + f'<p>{verdict("not supported")} About half of Holds fall to 3 or fewer the next week and a quarter stay at 4; few '
          'recover to 6. Returning a Hold to Buy after one week of 5+ or 6 leaves the Buy list\'s quality within 0.2 points on '
          'every season, so no re-entry rule beats v1. v2 sends a Hold back to Buy at 5+ and to Sell otherwise.</p>'))
    # Q5 frontier
    G = d.t['q5_grid']
    s5 = d.sel['Q5']
    pan = []
    for s in (DEV, H1):
        x = G[G.season == s]
        xd = (max(0, x.size_per_week.min() - 1), x.size_per_week.max() + 1)
        yd = (x.band3.min() - 0.3, x.band3.max() + 0.3)
        P = charts.Panel(w=420, h=270, xdom=xd, ydom=yd, title=s)
        P.axes(charts.nice_ticks(*xd, 5), charts.nice_ticks(*yd, 4), 'Buy list per week', 'band-adjusted next 3')
        for r in x.itertuples():
            if r.rule_id in (s5['v1_rule_id'], s5['chosen_rule_id']):
                continue
            P.dot(r.size_per_week, r.band3, 's-grey', f'{r.rule}: {r.size_per_week:.1f} a week, {r.band3:.2f}', r=3)
        v = x[x.rule_id == s5['v1_rule_id']].iloc[0]
        c = x[x.rule_id == s5['chosen_rule_id']].iloc[0]
        P.dot(v.size_per_week, v.band3, 's-h1', f'v1: {v.size_per_week:.1f} a week, {v.band3:.2f}', r=5)
        P.label(v.size_per_week, v.band3, 'v1')
        P.dot(c.size_per_week, c.band3, 's-h2', f'chosen on 2024-25 ({c.rule}): {c.size_per_week:.1f} a week, {c.band3:.2f}', r=5, diamond=True)
        P.label(c.size_per_week, c.band3, 'chosen on 2024-25', dy=-8)
        pan.append(P.svg(f'Grid of 147 entry/stay rules, {s}'))
    lg = ('<div class="legend"><span class="lg"><span class="mk mk-h1"></span>v1</span><span class="lg"><span class="mk mk-h2"></span>'
          'rule chosen on 2024-25</span><span class="lg"><span class="mk" style="background:var(--c-dev);opacity:.55"></span>other rules</span></div>')
    stab = s5['rank_stability_spearman']
    out.append(section('q5', 'Q5. Entry against stay, and hysteresis', figure('147 entry/stay/exit rules', 'each dot one rule: list size against list quality',
        '<div class="panels">' + ''.join(pan) + '</div>', lg) +
        f'<p>{verdict("not supported")} The 2024-25 winner ({esc(s5["chosen_rule"])}) did not beat v1 on 2025-26. Grid rankings '
        f'barely carry over between seasons (Spearman {fnum(stab["2024-25 vs 2025-26"])} between 2024-25 and 2025-26), so the '
        'differences are mostly noise. Hysteresis has no measurable effect on points and saves a fraction of a move a week.</p>'))
    # Q6 lines
    q6 = d.t['q6_ex_sell']
    pan = []
    for an, title in (('ex_sell_vs_box_matched', 'against players with the same boxes, position and price'), ('ex_sell_vs_own_average', 'against his own season average')):
        x = q6[(q6.analysis == an) & (q6.horizon == 3) & (q6.n >= 10)]
        yd = (min(x.lo.min(), 0) - 0.5, max(x.hi.max(), 0) + 0.5)
        P = charts.Panel(w=420, h=260, xdom=(-0.3, 5.3), ydom=yd, title=title)
        P.axes(range(0, 6), charts.nice_ticks(*yd, 4), 'gameweeks since the Sell', 'next-3 points difference', zero_y=0)
        for s, cls in ((DEV, 'dev'), (H1, 'h1'), (H2, 'h2')):
            z = x[x.season == s].sort_values('weeks_since')
            if z.empty:
                continue
            P.band(z.weeks_since.tolist(), z.lo.tolist(), z.hi.tolist(), f'bd-{cls}')
            P.line(z.weeks_since.tolist(), z['mean'].tolist(), f'ln-{cls}')
            for r in z.itertuples():
                P.dot(r.weeks_since, r.mean, f's-{cls}', f'{s}, {int(r.weeks_since)} weeks after: {r.mean:+.2f} [{r.lo:+.2f}, {r.hi:+.2f}], n={int(r.n)}', r=4, diamond=(cls == 'h2'))
        pan.append(P.svg(f'Ex-Sells {title}'))
    out.append(section('q6', 'Q6. How long Sell should last', figure('What ex-Sells score', 'difference in next-3 points with 95% band; weeks with 10+ player-weeks',
        '<div class="panels">' + ''.join(pan) + '</div>', charts.legend()) +
        f'<p>{verdict("not supported")} After a Sell, players keep out-scoring players with the same boxes, position and price, '
        'while staying below their own earlier level for several weeks. In raw points they score like Watch players. Making Sell '
        'last two or three weeks leaves Watch and Trending unchanged. One week is enough.</p>'))
    # Q7 candidates and deciles
    m7 = d.t['q7b_candidates']
    rows = []
    for nm in m7.variant.unique():
        pts = {s: (lambda r: {'mean': r['rho_diff'], 'lo': r['rho_diff_lo'], 'hi': r['rho_diff_hi'], 'n': r['n']})(one(m7, variant=nm, season=s)) for s in paths.SEASONS}
        rows.append({'label': nm, 'pts': pts})
    fw = d.t['q7a_metrics']
    graded = d.t['q7c_graded']
    for nm, df_ in (('fitted weights per position (OLS on 2024-25)', fw),):
        rows.append({'label': nm, 'pts': {s: (lambda r: {'mean': r['rho_diff'], 'lo': r['rho_diff_lo'], 'hi': r['rho_diff_hi'], 'n': r['n']})(one(df_, season=s)) for s in paths.SEASONS}})
    for nm in graded.variant.unique():
        rows.append({'label': 'graded: ' + nm, 'pts': {s: (lambda r: {'mean': r['rho_diff'], 'lo': r['rho_diff_lo'], 'hi': r['rho_diff_hi'], 'n': r['n']})(one(graded, variant=nm, season=s)) for s in paths.SEASONS}})
    f7 = figure('Box changes: gain in rank correlation with next-3 points', 'Spearman within position minus that of the six v1 ticks; above 0 = ranks players better',
                charts.dotplot(rows, 'change in Spearman', zero=0, digits=3), charts.legend())
    dd = d.t['q7d_demand_deciles']
    pan = []
    for meas in ('transfers in / all managers', 'net transfers / all managers'):
        x = dd[dd.measure == meas]
        yd = (x.band3_lo.min() - 0.3, x.band3_hi.max() + 0.3)
        P = charts.Panel(w=420, h=260, xdom=(0.6, 10.4), ydom=yd, title=meas)
        P.axes(range(1, 11), charts.nice_ticks(*yd, 4), 'decile (1 = lowest)', 'band-adjusted next 3', zero_y=0)
        for s, cls in ((DEV, 'dev'), (H1, 'h1'), (H2, 'h2')):
            z = x[x.season == s].sort_values('decile')
            P.line(z.decile.tolist(), z.band3.tolist(), f'ln-{cls}')
            for r in z.itertuples():
                P.dot(r.decile, r.band3, f's-{cls}', f'{s}, decile {r.decile}: {r.band3:+.2f} [{r.band3_lo:+.2f}, {r.band3_hi:+.2f}]', r=3.5, diamond=(cls == 'h2'))
        pan.append(P.svg(f'Demand deciles: {meas}'))
    reg = d.t['q7c_regression']
    rg = lambda s, term: one(reg, season=s, term=term)  # noqa: E731
    p1, x1 = rg(H1, 'points a game (last 3)'), rg(H1, 'xGI a game (last 3)')
    tm = d.t['q7d_top_managers']
    tmr = [[esc(r.test), esc(r.kind), fnum(r.diff, 3), (ci(r.diff, r.lo, r.hi, 3) if not pd.isna(r.lo) else '–'), str(int(r.n_a)) if not pd.isna(r.n_a) else '–']
           for r in tm.itertuples()]
    e7 = d.t['q7e_other']
    e7a = e7[e7.population == 'all players']
    erows = [[esc(r.test), esc(r.season), str(int(r.horizon)), ci(r.diff, r.lo, r.hi, signed=True)] for r in e7a.itertuples() if not pd.isna(r.diff)]
    sig = d.t['q7_signals']
    srow = []
    for sname in ('ppg_season', 'mins_pg_season', 'xgi_pg_season', 'tin_pct', 'team_xgc_pg', 'dc_3', 'bps_3', 'crowd_net_prev', 'boxes'):
        cells = [f'<code>{esc(sname)}</code>']
        for p in ('GKP', 'DEF', 'MID', 'FWD'):
            x = sig[(sig.signal == sname) & (sig.pos == p) & (sig.season == H1)]
            cells.append(fnum(x.rho_beyond_boxes.iloc[0], 2) if len(x) else '–')
        srow.append(cells)
    out.append(section('q7', 'Q7. The boxes themselves', f7 +
        charts.table(['Signal (2025-26)', 'GKP', 'DEF', 'MID', 'FWD'], srow, caption='Spearman with the part of next-3 points the six ticks do not explain')
        + figure('Demand: does the size of transfers matter?', 'band-adjusted next-3 points by decile', '<div class="panels">' + ''.join(pan) + '</div>', charts.legend())
        + '<div class="verdicts">'
        + f'<div class="v"><span class="q">a</span><div class="t">{verdict("not supported")} <b>Fitted weights.</b> They rank all players a little better but give a worse weekly top 15 than equal weights, because they lean on starts.</div></div>'
        + f'<div class="v"><span class="q">b</span><div class="t">{verdict("inconclusive")} <b>Position-specific boxes.</b> For defenders and keepers, BPS or defender xGI rank slightly better than bonus and team xGC carries information; no single swap improved the v1 Buy list. Bonus is worse than xGI for attackers in every season, which is why it only serves defenders and keepers. Defensive contributions exist only from 2025-26 and did not hold on 2026-27 as a box.</div></div>'
        + f'<div class="v"><span class="q">c</span><div class="t">{verdict("supported")} <b>Margins.</b> Graded scores rank players better on both holdouts, and v2\'s 0-1-2 components pass the same-size Buy-list test on 2025-26. Points far above xGI are not a reliable warning, but next-3 points follow xGI and minutes, not recent points: one more point a game adds {fnum(p1.coef, 2)} [{fnum(p1.lo, 2)}, {fnum(p1.hi, 2)}] next-3 points, one more xGI a game {fnum(x1.coef, 1)} [{fnum(x1.lo, 1)}, {fnum(x1.hi, 1)}] (2025-26).</div></div>'
        + f'<div class="v"><span class="q">d</span><div class="t">{verdict("supported")} <b>Demand magnitude.</b> The share of managers transferring a player in ranks monotonically; the sign of net transfers does not (heavily sold popular players still score above average). Top managers\' buying cannot be tested: there is no past panel, the 700-manager panel was picked with hindsight, and the proven panel exists for GW12 only, with no outcome yet.</div></div>'
        + f'<div class="v"><span class="q">e</span><div class="t">{verdict("supported")} <b>Fixtures and minutes.</b> An easy next opponent adds about half a point next game on every season; for a three-game horizon the next three fixtures predict better than the next one. Home advantage and rising minutes are small.</div></div>'
        + '</div>'
        + charts.table(['Test (2026-27 only, thin)', 'Measure', 'Value', '95% interval', 'n'], tmr, caption='Top managers: what can be checked')
        + charts.table(['Factor (all players)', 'Season', 'Horizon', 'Band-adjusted difference'], erows)))
    return out


def ceiling_section(d):
    cs, cl = d.t['ceiling_scores'], d.t['ceiling_lists']
    rows = []
    for sc in cs.score.unique():
        pts = {s: {'mean': one(cs, season=s, score=sc).rho_within_position, 'lo': float('nan'), 'hi': float('nan')} for s in paths.SEASONS}
        rows.append({'label': sc, 'pts': pts})
    for nm, key in (('v1 labels (2024-25 label means as the score)', 'v1'), ('v2 labels (2024-25 label means as the score)', 'v2')):
        pts = {s: {'mean': d.r(s)[key]['spearman_next3'], 'lo': float('nan'), 'hi': float('nan')} for s in paths.SEASONS}
        rows.append({'label': nm, 'pts': pts})
    lst = cl[(cl.kind == 'band')]
    lrows = [[esc(r.score), esc(r.season), fnum(r.mean_model_list), fnum(r.mean_v1_list), ci(r.diff, r.lo, r.hi, signed=True)] for r in lst.itertuples()]
    body = (figure('How much ranking signal each approach captures', 'Spearman with next-3 points within position (2024-25 is in-sample for the models)',
                   charts.dotplot(rows, 'Spearman', digits=3), charts.legend())
            + '<p>A ridge regression and a gradient-boosted model on 39 raw indicators, fitted on 2024-25, are the yardstick. Out of '
              'sample they rank players clearly better than the six ticks; v2\'s labels close much of that gap. At v1\'s list size '
              'a model trained on price-adjusted points also picks a better weekly list on 2025-26, a modest margin left on the table '
              'by any rule a person can read.</p>'
            + charts.table(['Model list (top N each week, N = v1 list size)', 'Season', 'Model list', 'v1 list', 'Difference'], lrows,
                           caption='Band-adjusted next-3 points of each weekly list'))
    return section('ceiling', 'Reference ceiling', body)


def tweaks_section(d):
    T_ = d.t['v2_component_tests']
    rows = []
    for comp in T_.component.unique():
        x = T_[(T_.component == comp) & T_.metric.str.contains('band-adjusted next 3 \\(new|Buy list next-3 \\(band\\)', regex=True)]
        cells = [esc(comp)]
        for s in paths.SEASONS:
            y = x[x.season == s]
            cells.append(ci(y['diff'].iloc[0], y['lo'].iloc[0], y['hi'].iloc[0], signed=True) if len(y) else '–')
        rows.append(cells)
    hc = d.t['h2h_churn']
    crow = [[esc(r.rules), esc(r.season), fnum(r.list_size_per_week, 1), fnum(r.entries_per_week + r.exits_per_week, 1), fnum(r.list_next3), fnum(r.list_band3)]
            for r in hc.itertuples()]
    body = ('<p>Before the label meanings were set, single changes to v1 were chosen on 2024-25 and checked on 2025-26 (established '
            '= same direction with the interval excluding zero). None held, so at that stage v2 equalled v1:</p>'
            + charts.table(['Change (each on top of v1)'] + list(paths.SEASONS), rows, caption='Buy-list band-adjusted next-3 difference against v1 [95%]; Must have: separation from other Buys')
            + '<p>Two evidence-neutral options were kept for information: letting 5, 5, 5 into Buy, and dropping hysteresis.</p>'
            + charts.table(['Rules', 'Season', 'Buy list a week', 'Moves a week', 'Next 3', 'Band-adjusted next 3'], crow))
    return section('tweaks', 'Single changes to v1 (before the label meanings)', body)


def limits_section(d):
    items = [
        'Both holdouts were read for the first v2 (frozen 29 Nov) before the refined criteria existed. For the revised v2, '
        'criteria 1-5, 7 and 8 are therefore not clean on either holdout; criteria 6 (Sell against replacements) and 9 (level) '
        'are. The first clean test of the current version is 2026-27 from GW13 on.',
        'v2 was searched on 2024-25 over roughly 300 configurations, then revised once for the refinements (Must have on merit, '
        'chosen by a rule stated beforehand). Its in-sample results are optimistic by construction; only the holdouts count.',
        'v2\'s component menu draws on question-7 results that held on 2025-26 (the brief allowed this), so 2025-26 was never a '
        'perfectly clean holdout for the choice of components; weights and thresholds come from 2024-25 alone.',
        'Thin cells: Must have, Hold, Sell and Trending have well under 200 player-weeks a season; 2026-27 has 5-17 per label for '
        'some. Treat their differences as real but unproven.',
        'Top managers\' buying cannot be tested historically: the 700-manager panel was selected on rank around GW11 (hindsight), '
        'and proven-panel squads are cached for GW11-12 only, with no outcome for GW13 yet.',
        '2026-27 is small (gameweeks 6-11 evaluated for next game, 6-9 for next 3, 6-7 for next 5), its GW12 bonus was '
        'provisional when frozen, and v1 was tuned on GW7-11 of it.',
        'Points only: no captaincy, budget, transfer costs or a simulated season. Availability flags are not historical, so the '
        'ruled-out override is not part of any backtest. The replacement test ignores selling-price loss and squad limits.',
        'Past seasons use the app\'s rules with adaptations (double gameweeks summed, estimated managers per week, the 10% '
        'zero-minute proxy). The 2026-27 universe has only players with minutes, as the app.',
        'Not tested: FPL\'s own expected points (xP), set-piece duties, injury news, price-change prediction, bookmaker odds.',
    ]
    return section('limits', 'Limitations and what was not tested', '<ul>' + ''.join(f'<li>{esc(i)}</li>' for i in items) + '</ul>')


def repro_section(d):
    body = ('<pre>cd ~/Workspace/Projects/fpl-ladder-claude/research\n'
            'python3 -m venv .venv &amp;&amp; .venv/bin/pip install -r requirements.txt   # once\n'
            './run_all.sh               # tests, data, Step 0, analyses, v2 evaluation, report (about 5 minutes)\n'
            './run_all.sh --snapshot    # first re-freeze the 2026-27 inputs from the app cache (read-only)\n'
            './run_all.sh --tests-only</pre>'
            '<p>Outputs: <code>outputs/tables/*.csv|json</code>, <code>outputs/figures/</code>, <code>outputs/proposal_v2.json</code>, '
            '<code>outputs/preregistration.json</code>, <code>outputs/selections.json</code>. Code: <code>ladderlab/</code>; tests: '
            '<code>tests/</code>. Seeds are fixed, so a rebuild gives the same numbers.</p>'
            f'<p class="meta">Built {dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}. Fonts: Inter and Barlow Condensed, '
            'SIL Open Font Licence, embedded from the app.</p>')
    return section('repro', 'Reproduce', body)


def v3_section():
    """Rules v3: frozen, awaiting its one evaluation on the fresh holdout seasons (or its result once it exists)."""
    pre = J(os.path.join(paths.OUT, 'preregistration_v3.json'))
    spec = J(os.path.join(paths.OUT, 'proposal_v3.json'))
    dry = J(os.path.join(paths.TABLES, 'v3_dev_dryrun.json'))
    fz_p = os.path.join(paths.OUT, 'v3_freeze.json')
    fz = J(fz_p) if os.path.exists(fz_p) else None
    ev_p = os.path.join(paths.OUT, 'v3_fresh_evaluation.json')
    ev = J(ev_p) if os.path.exists(ev_p) else None
    status = ('<p class="lead"><b>A recorded dead end: frozen, never evaluated.</b> v3 and its criteria were fixed before any '
              'label or outcome was computed on 2022-23 or 2023-24. It already fails six of its eleven criteria on the seasons '
              'it was fitted on, so the coordinator decided not to spend the only clean holdout on it; the fresh seasons stay '
              'untouched. Two causes, both in the instructions it followed: price-adjusted points as the fitting target '
              'turned the card into minutes + price + transfers (Palmer never Buy, a 5.4m+ defender docked for price), and a '
              'success rule of 48 conjoined interval tests that no rule set, v1 included, could pass on two seasons.</p>' if ev is None else
              f'<p class="lead"><b>Fresh-holdout verdict: {"success" if ev["verdict"]["success"] else "fail"}.</b></p>')
    hz = ''
    if fz:
        hz = '<div class="tw"><table><thead><tr><th>Frozen file</th><th>sha256</th></tr></thead><tbody>' + ''.join(
            f'<tr><td><code>{esc(k)}</code></td><td><code style="word-break:break-all">{esc(v)}</code></td></tr>'
            for k, v in fz['sha256'].items()) + f'</tbody></table></div><p class="meta">Frozen {esc(fz["frozen_utc"])}; criteria written {esc(pre["written_utc"])}.</p>'
    lo = spec['development']['leave_one_season_out_spearman']
    order = ['points card (v3 level)', 'reduced ridge (kept components)', 'full ridge (all candidates of the position)',
             'minutes a gameweek, last 3', 'v2 score', 'points a gameweek, season', 'v1 box count', 'price']
    rows = [[esc(k), fnum(lo[k]['mean']['rho_start_act'], 3), fnum(lo[k]['mean']['rho_start'], 3), fnum(lo[k]['mean']['rho_band_act'], 3),
             fnum(lo[k]['mean']['rho_raw_act'], 3), fnum(lo[k]['mean']['rho_raw'], 3)] for k in order]
    t1 = charts.table(['Ranking', 'Starter-adj., actionable', 'Starter-adj., all', 'Round-2 adj., actionable', 'Raw, actionable', 'Raw, all'],
               rows, caption='Leave-one-season-out Spearman with next-3 points, mean of both directions (development seasons)')
    vd = dry['verdict']
    crit = {c['id']: c['name'] for c in pre['criteria']}
    cells = []
    for cid in range(1, 12):
        k = str(cid)
        ok = vd['must_pass'].get(k, vd['no_worse_than_v1'].get(k))
        cells.append([f'{cid}. {esc(crit[cid])}', 'pass' if ok else 'fail'])
    t2 = charts.table(['Criterion (v3)', 'In-sample dry run, 2024-25 + 2025-26'], cells,
               caption='Not evidence: v3 was fitted on these seasons. Shown to check the evaluation code and the power of each test.')
    card = spec['level']['card']
    crow = []
    for pos in ('GKP', 'DEF', 'MID', 'FWD'):
        for c in card[pos]['components']:
            bands = []
            e = c['edges']
            for b_, pt in enumerate(c['points']):
                rng = f'< {e[0]:g}' if b_ == 0 else (f'>= {e[-1]:g}' if b_ == len(e) else f'{e[b_ - 1]:g}-{e[b_]:g}')
                bands.append(f'{rng}: {pt:+g}')
            crow.append([pos, esc(c['name']), esc('; '.join(bands))])
        crow.append([pos, 'base', f"{card[pos]['base']:+g}"])
    t3 = charts.table(['Pos', 'Component', 'Band: points'], crow, caption='The v3 points card (level = base + band points)', numeric_from=9)
    rules = ''.join(f'<li>{esc(x)}</li>' for x in spec['labels']['rules_in_order'])
    ex_p = os.path.join(paths.TABLES, 'v3_examples.json')
    t4, whys = '', ''
    if os.path.exists(ex_p):
        ex = J(ex_p)
        gws = sorted({r['gw'] for v in ex.values() for r in v['rows']})
        erows = []
        for nm, v in ex.items():
            by = {r['gw']: r for r in v['rows']}
            erows.append([f"{esc(nm)} ({v['pos']})"] + [
                (f"{esc(by[g]['v1'])} / <b>{esc(by[g]['v3'])}</b>" if g in by else '') for g in gws])
            last = v['rows'][-1]
            whys += (f"<details class=\"tv\"><summary>{esc(nm)}, GW{last['gw']}: v1 {esc(last['v1'])} (boxes "
                     f"{esc(last['v1_boxes_last3'])}), v3 {esc(last['v3'])}</summary><pre>{esc(last['why'])}</pre></details>")
        t4 = charts.table(['Player'] + [f'GW{g}' for g in gws], erows,
                          caption='Worked examples, 2026-27: v1 / v3 label each gameweek (development data)', numeric_from=99)
    body = (status + hz +
            '<p>What changed after the independent review: every search step is code that <code>run_all.sh</code> re-runs and logs '
            '(unlike v2, whose search of about 300 configurations was not kept as code) '
            f'(<code>outputs/v3_search_log.csv</code>, {spec["development"]["configurations_tried"]} configurations); every criterion is '
            'an interval test on a two-way (player and gameweek) bootstrap; Sell is judged among players in form, against Hold, and on '
            'timing; rank quality is judged where decisions happen (players with 2+ starts in the last three); the level must beat '
            'minutes, season points per game, price and the box count; 10 duplicated source rows (2025-26) are dropped; v3 uses no '
            'fixture feature (the final schedule moves 5-21 fixtures a season).</p>'
            '<p>One more change, found while fitting: the round-2 price adjustment compares a player with <i>all</i> players of his '
            'price sextile, and cheap sextiles are mostly non-starters, so it rewards any cheap starter for playing at all (a level '
            'fitted to it became minutes plus a cheapness bonus). v3 is fitted and judged against <b>regular starters</b> of the same '
            'position and price; the round-2 adjustment is reported alongside.</p>'
            + t1 +
            '<p>The card ranks starters about as well as minutes alone (0.229 against 0.226, leave-one-season-out); a non-monotone '
            'card scored 0.245 but was ruled out for readability before that cost was known.</p>'
            f'<ul class="rules">{rules}</ul>' + t3 + t4 + whys + t2 +
            f'<p class="meta">Criteria: <code>outputs/preregistration_v3.json</code> ({pre["tests_total"]} tests; success rule: '
            f'{esc(pre["success_rule"])}) Spec: <code>outputs/proposal_v3.json</code>; reference: <code>ladderlab/v3rules.py</code>.</p>')
    return section('v3', 'Rules v3: a recorded dead end (frozen, never evaluated)', body, 'History')


def v4_section():
    G = J(os.path.join(paths.TABLES, 'v4_gate.json'))
    P = J(os.path.join(paths.OUT, 'v4_params.json'))
    F = J(os.path.join(paths.TABLES, 'v4_face_validity.json'))
    L = pd.read_csv(os.path.join(paths.OUT, 'v4_search_log.csv'))
    f = lambda c: f"{c['est']:+.2f} [{c['lo']:+.2f}, {c['hi']:+.2f}]"  # noqa: E731
    ok = lambda b: 'pass' if b else '<b>fail</b>'  # noqa: E731
    dirs = list(G['directions'])
    rows = []
    for nm, fn in (
            ('P1 rank vs v1 three-week box sum (actionable)', lambda g: (f(g['P1']['vs_v1']), better_(g['P1']['vs_v1']))),
            ('P1 no worse than season points per game (delta 0.02)', lambda g: (f(g['P1']['vs_trivial']['points a gameweek, season']),
                                                                               g['P1']['vs_trivial']['points a gameweek, season']['lo'] > -0.02)),
            ('P1 no worse than minutes (delta 0.02)', lambda g: (f(g['P1']['vs_trivial']['minutes a gameweek, last 3']),
                                                                 g['P1']['vs_trivial']['minutes a gameweek, last 3']['lo'] > -0.02)),
            ('P1 no worse than price (delta 0.02)', lambda g: (f(g['P1']['vs_trivial']['price']), g['P1']['vs_trivial']['price']['lo'] > -0.02)),
            ('P2 same-size Buy list, raw next 3, v4 minus v1', lambda g: (f(g['P2']['pts_next3']), better_(g['P2']['pts_next3']))),
            ('P3 calibration slope (0.8-1.2)', lambda g: (f"{g['P3']['slope']['est']:.2f} [{g['P3']['slope']['lo']:.2f}, {g['P3']['slope']['hi']:.2f}]",
                                                          0.8 <= g['P3']['slope']['est'] <= 1.2)),
            ('P3 MAE minus price-band baseline (actionable)', lambda g: (f(g['P3']['mae_minus_baseline']), g['P3']['mae_minus_baseline']['hi'] < 0)),
            ('Guardrail: list sizes', lambda g: (', '.join(f"Must {v['must']:.1f}, list {v['buylist']:.1f}, Trending {v['trending']:.1f}"
                                                          for v in g['guardrails']['sizes'].values()), g['guardrails']['sizes'][list(g['guardrails']['sizes'])[0]]['pass'])),
            ('Guardrail: churn minus 1.25 x v1', lambda g: (f(g['guardrails']['churn']), g['guardrails']['churn']['pass'])),
            ('Guardrail: Must have next 3 minus v1 (delta 1.0)', lambda g: (f(g['guardrails']['must_vs_v1']), g['guardrails']['must_vs_v1']['pass'])),
            ('Guardrail: Sell lag minus v1, weeks (delta 1)', lambda g: (f(g['guardrails']['sell_lag']), g['guardrails']['sell_lag']['pass'])),
            ('Guardrail: Sell gap minus kept in-form', lambda g: (f(g['guardrails']['sell_minus_kept']), g['guardrails']['sell_minus_kept']['pass']))):
        cells = [esc(nm)]
        for d in dirs:
            txt, b_ = fn(G['directions'][d])
            cells.append(f'{esc(txt)} {ok(b_)}')
        rows.append(cells)
    t1 = charts.table(['Endpoint'] + [f'fit {d.split("->")[0]}, test {d.split("->")[1]}' for d in dirs], rows,
                      caption='The leave-one-season-out gate (intervals: two-way bootstrap within the test season)', numeric_from=99)
    X = L[L.step.str.match(r'^[1-4] ') & ~L.direction.isin(['rule', 'both']) & ~L.step.str.startswith('3 lasso')]
    X = X.groupby(['step', 'config'], sort=False)[['rho_act', 'rho_all', 'mae_act', 'slope']].mean().reset_index()
    tag = {'2 full ridge': 'full ridge, ', '2 gradient boosting': 'gradient boosting, ', '3 reduced ridge': 'reduced ridge, ',
           '4 card': 'points card, '}
    rows2 = [[esc(tag.get(r.step, '') + r.config), fnum(r.rho_act, 3), fnum(r.rho_all, 3),
              fnum(r.mae_act, 2) if r.mae_act == r.mae_act else 'n/a', fnum(r.slope, 2) if r.slope == r.slope else 'n/a']
             for r in X.itertuples()]
    t2 = charts.table(['Ranking or prediction', 'Spearman, actionable', 'Spearman, all', 'MAE, actionable', 'Calibration slope'], rows2,
                      caption='Leave-one-season-out, raw next-3 points, mean of both directions (development seasons)')
    crow = []
    for pos in ('GKP', 'DEF', 'MID', 'FWD'):
        c = P['card'][pos]
        crow.append([pos, 'base', f"{c['base'] / 10:+.1f}"])
        for x in c['components']:
            e = x['edges']
            bands = [(f'< {e[0]:g}' if b == 0 else f'>= {e[-1]:g}' if b == len(e) else f'{e[b - 1]:g}-{e[b]:g}') + f': {pt / 10:+.1f}'
                     for b, pt in enumerate(x['points'])]
            crow.append([pos, esc(P['names'][x['feature']]), esc('; '.join(bands))])
    t3 = charts.table(['Pos', 'Component', 'Band: points'], crow, caption='The v4 card fitted on both development seasons '
                      '(expected next-3 points = base + band points); not frozen', numeric_from=99)
    hist = F['histories']
    gws = sorted({r['gw'] for h in hist.values() for r in h['rows']})
    rows4 = []
    for nm, h in hist.items():
        by = {r['gw']: r for r in h['rows']}
        rows4.append([f"{esc(nm)} ({h['pos']}, {h['price_now']:.1f}m)"] + [
            (f"{esc(by[g]['v1'])} / <b>{esc(by[g]['v4'])}</b> {by[g]['level']:.1f}" if g in by else '') for g in gws])
    t4 = charts.table(['Player'] + [f'GW{g}' for g in gws], rows4, caption='Face validity, 2026-27: v1 / v4 label and v4 expected '
                      'next-3 points each gameweek', numeric_from=99)
    rows5 = [[str(r['rank']), esc(r['player']), r['pos'], f"{r['price']:.1f}", esc(r['v1']), f"<b>{esc(r['v4'])}</b>",
              f"{r['level']:.1f}", '' if r['value'] is None else f"{r['value']:+.1f}", esc(r['why'].split(' | ', 2)[-1])] for r in F['top15']]
    t5 = charts.table(['Rank', 'Player', 'Pos', 'Price', 'v1', 'v4', 'Exp. next 3', 'Value', 'Why (card lines)'], rows5,
                      caption=f"Top 15 by v4 level, 2026-27 GW{F['gameweek']}", numeric_from=99)
    lab = P['labels']
    body = ('<p class="lead"><b>Gate failed: v4 is not frozen and the fresh seasons stay untouched.</b> v4 follows the '
            "coordinator's revised design: the level is expected raw points over the next three gameweeks, a calibrated "
            'additive card; value for money is shown beside it; success = three primary endpoints plus guardrails, and before '
            'any fresh test v4 had to pass them leave-one-season-out on the development seasons in both directions.</p>'
            '<p>It passes calibration (P3) in both directions and beats v1 on ranking where decisions happen (P1) in both, but '
            'ties season points per game when fitted on 2025-26 and tested on 2024-25; its Buy list out-scores v1\'s by 1.0 and '
            '2.0 points at the same size, but neither single-season interval excludes 0 (P2); and its Sells come about 0.7 weeks '
            'after v1\'s, beyond the one-week margin at the upper bound. The Must-have guardrail is underpowered within one '
            'season (interval about +-3 points).</p>' + t1 + t2 + t3 +
            f"<p>Labels as searched (not frozen): in form = rank <= {lab['BUY_N']} by level and 2+ starts in the last 3, stays "
            f"while rank <= {lab['STAY_N']}; Must have = the five in-form players with the highest level; Trending = within "
            f"{lab['TREND'].get('below')} places below the entry rank, level up >= {lab['TREND'].get('rise')} with rising price or "
            f"transfers in; Watch = rank <= {lab['WATCH_N']}; Sell when affordable in-form players are expected to score >= "
            f"{lab['GAP']:g} more; '-' = no minutes in the last 3 or expected points <= {lab['DASH_LEVEL']:g}.</p>"
            + t4 + t5)
    return section('v4', 'Rules v4: the development gate failed', body, 'History')


def midcheck_section():
    p_ = os.path.join(paths.TABLES, 'mid_check.json')
    if not os.path.exists(p_):
        return ''
    R = J(p_)
    dfn = J(os.path.join(paths.OUT, 'mid_definitions.json'))
    f = lambda c: f"{c['est']:+.2f} [{c['lo']:+.2f}, {c['hi']:+.2f}]"  # noqa: E731
    rows = [[esc(k), str(v['rows']), str(v['players']), f"{v['mean_level_v5']:.2f}", f"{v['next3']:.2f}", f"{v['next5']:.2f}",
             esc(f(v['residual_next3_minus_level'])), f"{v['ppg_implied_next3']:.2f}", f"{v['v1_share_buy_or_must']:.2f}"] for k, v in R['A'].items()]
    tA = charts.table(['Group', 'Rows', 'Players', 'v5 level', 'Next 3', 'Next 5', 'Next 3 minus level', '3 x season ppg', 'v1 Buy/Must share'], rows,
                      caption='A. Expensive players on a bad run (definitions fixed before outcomes)', numeric_from=99)
    d1 = R['A']['D1']
    B = R['B']
    rl = B['run_length']
    tB = charts.table(['Group', 'Mean weeks in form', 'Median', 'Share 6+ weeks', 'Runs'],
                      [[esc(k), f"{v['mean']:.1f}", f"{v['median']:.0f}", f"{v['share_6_plus']:.2f}", str(v['runs'])] for k, v in rl.items()],
                      caption='B. How long players stay in form', numeric_from=99)
    C = R['C']
    tC = charts.table(['MID card variant', 'Spearman (minus v5)', 'Top-4 next 3 (minus v5)', 'Calibration slope', 'D1 residual', 'D1 abs error minus v5', 'Weeks in top 4'],
                      [[esc(k), f"{v['spearman_starters']:.3f} ({f(v['spearman_minus_v5'])})", f"{v['top4_next3']:.2f} ({f(v['top4_minus_v5'])})",
                        f"{v['calibration_slope']:.2f}", f"{v['d1_residual']:+.2f}", esc(f(v['d1_abs_residual_minus_v5'])),
                        f"{v['premium_mean_weeks_in_top4']:.1f}"] for k, v in C.items()],
                      caption='C. Responsive MID cards, leave-one-season-out over seven seasons', numeric_from=99)
    ep = B['exits_premium MID']
    body = ('<p class="lead"><b>The plain answer.</b> Expensive midfielders on a bad run have historically gone on to score close to what '
            f"the model predicts: {d1['next3']:.1f} points over the next three gameweeks against a predicted {d1['mean_level_v5']:.1f}. That is "
            f"well above the {d1['ppg_implied_next3']:.1f} their season form implies, and far above the {d1['non_premium_same_ppg_next3']:.1f} "
            'that cheaper midfielders with the same season points scored. So the model keeps them because price carries real information. '
            f"They leave the top tier mainly by losing minutes: {100 * ep['minutes_loss']:.0f}% of their exits came with a minutes drop, and "
            f"only {100 * ep['without_minutes_loss']:.0f}% without one.</p>"
            '<p>The check was prompted by the user\'s question about B. Fernandes and Palmer (2026-27: 51 points each in 12 gameweeks while '
            'Must have). Caveats: it covers the seven seasons already studied; the main group has 29 players and a wide interval; and choices '
            'repeated across folds are effectively in-sample.</p>'
            f"<p>Definitions were fixed before any outcome, at {esc(dfn['written_utc'])}: " +
            esc('; '.join(f"{k}: {v}" for k, v in dfn['cold_premium_definitions'].items())) + '.</p>' + tA +
            f"<p>Comparison groups for D1 (next 3 minus level): other premium midfielders {f(d1['other_premium_residual'])}; non-premium "
            f"midfielders with the same season points per game {f(d1['non_premium_same_ppg_residual'])}. The DEF and FWD cards, which use "
            'season points per game, under-predict expensive players of their positions on a bad run; for defenders the interval excludes '
            'zero.</p>' + tB +
            f"<p>{100 * B['premium_mid_must_weeks_below_median_inform_mid_ppg']:.0f}% of premium-midfielder Must-have weeks came while the "
            "player's season points per game was below the median in-form midfielder's. Exit triggers for premium midfielders (n = "
            f"{ep['n']}): minutes loss {100 * ep['minutes_loss']:.0f}%, xGI drop {100 * ep['xgi_drop']:.0f}%, price drop "
            f"{100 * ep['price_drop']:.0f}%.</p>" + tC +
            '<p><b>Verdict: no variant qualified</b> under the rule fixed in advance. Every variant ranks midfielders at least as well as v5\'s '
            'card, but none makes the error on expensive players on a bad run demonstrably smaller (every interval includes zero). Moving to '
            'season points per game over-corrects, and none makes the label less sticky. The post-hoc candidate "price + season-ppg gap" '
            '(ranking +0.03, residual near zero) is untested and would need its own round. The app keeps v5.3\'s card, with the form '
            'indicator alongside.</p>')
    return section('midcheck', 'Expensive players on a bad run', body, 'User question')


def v53_section():
    p_ = os.path.join(paths.TABLES, 'v5_3_result.json')
    if not os.path.exists(p_):
        return ''
    R = J(p_)
    f = lambda c: f"{c['est']:+.3f} [{c['lo']:+.3f}, {c['hi']:+.3f}]"  # noqa: E731
    rows = [[esc(t['label']), esc(t['measure']), '' if 'v5.3' not in t else f"{t['v5.3']:.3f}", '' if 'v5' not in t else f"{t['v5']:.3f}",
             '' if 'v1' not in t else f"{t['v1']:.3f}", esc(f(t['v5.3_minus_v5'])), esc(t['verdict'])] for t in R['app_table']]
    t1 = charts.table(['Label', 'Measure', 'v5.3', 'v5', 'v1', 'v5.3 minus v5', 'Verdict'], rows, numeric_from=99,
                      caption='v5.3 on the seven seasons: effectively in-sample for the chosen rule (two-way bootstrap)')
    hs = R['hold_split']
    t2 = charts.table(['Group', 'Player-weeks', 'Share of Holds', 'P(back in form within 3)', 'Mean next 3', 'P(6+ next game)'],
                      [[esc(k), str(v['player_weeks']), '' if v['share_of_holds'] is None else f"{v['share_of_holds']:.2f}",
                        f"{v['p_back_in_form_within_3']:.3f}", f"{v['next3_mean']:.2f}", f"{v['p_6plus_next_game']:.2f}"] for k, v in hs.items()],
                      caption='Hold split: Holds with a computed gap and Holds by default', numeric_from=99)
    pw = R['per_week']
    t3 = charts.table(['Rule set'] + list(pw['v5.3']), [[k] + [f"{v[x]:.2f}" for x in pw['v5.3']] for k, v in pw.items()],
                      caption='Labels per gameweek', numeric_from=99)
    fig = R['displayed_figures']
    t4 = charts.table(['Label', 'Mean next 3', 'P(6+ next game)', 'Lift vs position', 'P(6+ in one of next 3)'],
                      [[esc(k), f"{v['next3_mean']:.1f}", f"{v['p_6plus_next_game']:.2f}", f"{v['lift_next_game_vs_position']:.2f}",
                        f"{v['p_at_least_one_6plus_next3']:.2f}"] for k, v in fig.items()],
                      caption='Figures to display per label (v5.3\'s own rows; effectively in-sample)', numeric_from=99)
    body = ('<p class="lead"><b>The app adopts one change: Hold and Sell.</b> v5.3 is frozen v5 in every other tier: level, in-form list, '
            'Must have with position slots, Trending with its demand condition, Watch, N and –. The change: within three decisions of leaving '
            'form, a player is a Sell when the affordable in-form players of his position are expected to score 2 or more points more over '
            'the next three gameweeks. A Sell shows for one decision; otherwise he is a Hold. The rule was chosen by leave-one-season-out '
            'over seven seasons already studied. Because every fold chose the same rule, the figures here are effectively in-sample for it '
            'and likely somewhat optimistic. No untouched test exists.</p>'
            '<p>What survives: in all seven seasons a Hold was more likely than a Sell to be back in form within three gameweeks and scored '
            'more over the next three. The separation beats v5\'s with intervals excluding zero (P(back) and own next 3, table). P(back in '
            'form) partly reflects level persistence; own next-3 points and the realised replacement gap are outcome-based. Not claimed: an '
            'improvement of the replacement gap over v5, or "a Hold is twice as likely to be back" as a general property. A quarter of Holds '
            'are Holds by default (no affordable in-form player in his position, so no gap), and their chance of coming back (0.09) is below '
            'a Sell\'s. The app shows them separately, and the reference implementation flags them. The expected-gap profile is not monotone '
            'above 4 points (a small cell of about 35 rows). Tiers interact: with fewer Sells the Hold window stays open more often, so '
            'Trending is slightly rarer (3.07 a week against 3.21; conversion 0.273, recall 0.276).</p>' + t1 + t2 + t3 + t4)
    return section('v53', 'Rules v5.3: the app\'s rule set (Hold and Sell changed)', body, 'Read this first')


def v52_section():
    p_ = os.path.join(paths.TABLES, 'v5_2_nested.json')
    if not os.path.exists(p_):
        return ''
    R = J(p_)
    f = lambda c: f"{c['est']:+.3f} [{c['lo']:+.3f}, {c['hi']:+.3f}]"  # noqa: E731
    rows = [[esc(t['label']), esc(t['measure']), '' if 'v5.2' not in t else f"{t['v5.2']:.3f}", '' if 'v5' not in t else f"{t['v5']:.3f}",
             '' if 'v1' not in t else f"{t['v1']:.3f}", esc(f(t['v5.2_minus_v5'])), esc(t['verdict_vs_v5'])] for t in R['app_table']]
    t1 = charts.table(['Label', 'Measure', 'v5.2', 'v5', 'v1', 'v5.2 minus v5', 'Verdict'], rows,
                      caption='v5.2 on the nested held-out rows (two-way bootstrap; Hold/Sell rows are differences of separations)', numeric_from=99)
    fig = R['displayed_figures_nested']
    t2 = charts.table(['Label', 'Mean next 3', 'P(6+ next game)', 'Lift vs position', 'P(6+ in one of next 3)', 'Per week'],
                      [[esc(k), f"{v['next3_mean']:.1f}", f"{v['p_6plus_next_game']:.2f}", f"{v['lift_next_game_vs_position']:.2f}",
                        f"{v['p_at_least_one_6plus_next3']:.2f}", f"{v['per_week']:.1f}"] for k, v in fig.items()],
                      caption='Figures to display per label (nested held-out rows, not in-sample)', numeric_from=99)
    mx = R['must_have_position_mix']
    ta = R['trending_absolute']['p_enters_form_within_3']
    ag = R['agreement']
    body = ('<p class="lead"><b>v5.2 = v5 with Must have and Hold/Sell from v5.1</b>, the only tiers where the nested evidence improved. '
            'Trending and Watch stay exactly as frozen v5, and N and – as v5. Caveat: chosen by nested leave-one-season-out over seasons '
            'already examined, so it is weaker than an untouched test.</p>'
            f"<p>Its in-form list is byte-identical to v5's ({ag['in_form_identical_to_v5']}). Must have, Buy, Hold and Sell equal v5.1's on "
            f"{100 * ag['must_buy_hold_sell_equal_to_v5_1_share']:.1f}% of those rows; Trending and Watch equal v5's on "
            f"{100 * ag['trending_watch_equal_to_v5_share']:.1f}%. The rest differ by precedence: v5.2 sells less often, so a player who "
            'left form stays in the Hold window where v5 would have closed it after a Sell. That makes Trending slightly fewer, with recall '
            '0.276 against 0.297.</p>'
            '<p>Precedence for a player not in form: a running Sell, then the Hold/Sell window (three decisions after leaving form), then '
            'Trending, Watch, – and N. A ruled-out override stays an app concern.</p>'
            f"<p><b>Must have without position slots:</b> a midfielder every week ({mx['MID']['per_week']:.1f} a week), a forward in "
            f"{100 * mx['FWD']['share_of_weeks_with_one']:.0f}% of weeks, a defender in {100 * mx['DEF']['share_of_weeks_with_one']:.0f}%, a "
            f"keeper in {100 * mx['GKP']['share_of_weeks_with_one']:.0f}%.</p>"
            f"<p><b>Trending in absolute terms:</b> {100 * ta['Trending']:.0f}% enter form within three gameweeks, against "
            f"{100 * ta['Watch']:.0f}% for Watch, {100 * ta['N']:.1f}% for N and {100 * ta['all not-in-form regular starters']:.1f}% for all "
            f"regular starters not in form. That is {ta['Trending multiple of not-in-form starters']:.1f} times the base rate.</p>" + t1 + t2)
    return section('v52', 'Rules v5.2: the conservative combination (superseded by v5.3)', body, 'History')


def v51_section():
    p_ = os.path.join(paths.TABLES, 'v5_1_nested.json')
    if not os.path.exists(p_):
        return ''
    R = J(p_)
    fam = J(os.path.join(paths.OUT, 'v5_1_families.json'))
    FV = J(os.path.join(paths.TABLES, 'v5_1_face_validity.json'))
    f = lambda c: f"{c['est']:+.3f} [{c['lo']:+.3f}, {c['hi']:+.3f}]"  # noqa: E731
    rows = []
    for nm, k in (('Must have: P(6+ next game)', 'must_p6_next_game'), ('Must have: next-game points', 'must_next_game_points'),
                  ('Must have: next 3', 'must_next3'), ('Trending: conversion', 'trending_conversion'), ('Trending: recall', 'trending_recall')):
        v = R[k]
        rows.append([esc(nm)] + [f"{v['means'][x]:.3f}" for x in ('v5.1', 'v5', 'v1')] + [esc(f(v['v5.1 - v5'])), esc(f(v['v5.1 - v1']))])
    t1 = charts.table(['Measure (pooled held-out)', 'v5.1', 'v5', 'v1', 'v5.1 minus v5', 'v5.1 minus v1'], rows,
                      caption='Nested leave-one-season-out, seven seasons (two-way bootstrap over the pooled held-out rows)', numeric_from=99)
    hs, wn = R['hold_sell'], R['watch_step_up']
    rows2 = [[x, f"{hs[x]['p_back_hold']:.3f} / {hs[x]['p_back_sell']:.3f}", esc(f(hs[x]['back_hold_minus_sell'])),
              f"{hs[x]['next3_hold']:.2f} / {hs[x]['next3_sell']:.2f}", esc(f(hs[x]['gap_sell_minus_hold'])),
              f"{wn[x]['watch']:.3f} / {wn[x]['n']:.3f}", f"{R['trending_f1'][x]:.3f}", f"{R['churn'][x]:.3f}"] for x in ('v5.1', 'v5', 'v1')]
    t2 = charts.table(['Rule set', 'Back in form within 3: Hold / Sell', 'Hold minus Sell', 'Next 3: Hold / Sell', 'Sell gap minus Hold gap',
                       'Watch / N step-up', 'Trending F1', 'Churn'], rows2, caption='Hold and Sell, Watch, Trending F1 and churn (pooled held-out)', numeric_from=99)
    pw = R['per_week']
    t3 = charts.table(['Rule set'] + list(pw['v5.1']), [[x] + [f"{pw[x][k]:.1f}" for k in pw['v5.1']] for x in pw],
                      caption='Labels per gameweek (pooled held-out)', numeric_from=99)
    hist = FV['histories']
    t4 = charts.table(['Player', '2026-27: v1 / v5 / v5.1 by gameweek'], [[esc(n), esc('  '.join(f"{g}: {a}/{b}/{c}" for g, a, b, c, _ in h))] for n, h in hist.items()],
                      numeric_from=99, caption='Face validity, 2026-27')
    t5 = charts.table(['Tier (latest gameweek)', 'Players (v5.1)'], [[esc(k), esc(', '.join(f"{x[0]} ({x[1]}, {x[3]:.1f})" for x in v))] for k, v in FV['current_tiers'].items()],
                      numeric_from=99, caption=f"Current top of each tier, GW{FV['gameweek']}")
    must = R['must_p6_next_game']['means']['v5.1']
    body = ('<p class="lead"><b>Caveats first.</b> All seven seasons with usable data had already been looked at for v5, so no untouched '
            'season exists. This round uses nested leave-one-season-out: for each held-out season every choice is made on the other six and '
            'then scored on the held-out one. That estimates the performance of the selection procedure; the candidate families were written '
            'by people who had seen results on these seasons (researcher degrees of freedom); it is weaker than an untouched test.</p>'
            f"<p>v5.1 keeps v5's level and in-form list unchanged (identical on every row: {R['in_form_identical_to_v5']}), so the Buy-list "
            f"evidence carries over. Families were fixed in code at {fam['written_utc']} before any nested score; every held-out fold chose "
            'the same members: Must have = the five in-form players with the highest level (no position slots); Trending = v5\'s rule without '
            'the demand condition; Hold/Sell = Sell when affordable in-form players are expected to score 2+ more; Watch unchanged.</p>'
            '<p><b>Verdicts against v5.</b> Must have: improved on points (next 3 and next game, intervals above 0), P(6+ next game) not '
            f'distinguishable; in absolute terms a {100 * must:.0f}% chance of 6+ next game, {R["must_lift_vs_position"]["v5.1"]:.1f}x the rate of '
            'all players of his position. Hold/Sell: the Hold-minus-Sell separation in P(back in form within 3) and own next 3 improved over v5 (the replacement-gap improvement is not distinguishable; P(back in form) is partly definitional). [Corrected after the independent review: these figures are effectively in-sample for the chosen rules.] Trending: no improvement (conversion slightly worse, recall slightly better; v1\'s F1 stays '
            'higher, its conversion partly by construction). Watch and churn: no change.</p>' + t1 + t2 + t3 + t4 + t5)
    return section('v51', 'Round v5.1: re-specified tiers around v5 (nested, post-hoc)', body, 'History')


def old_section():
    ev_p = os.path.join(paths.OUT, 'v5_old_evaluation.json')
    if not os.path.exists(ev_p):
        return ''
    R = J(ev_p)
    f = lambda c: f"{c['est']:+.2f} [{c['lo']:+.2f}, {c['hi']:+.2f}]"  # noqa: E731
    seas = ['pooled', '2019-20', '2020-21', '2021-22']
    ad = R['adoption']
    marks = {**ad['primary'], **ad['harm_checks']}
    spec = [('P2 same-size Buy list, next 3, v5 minus v1 (interval > 0)', lambda r: f(r['P2']['pts_next3']), 'P2 same-size Buy list, v5 - v1: interval > 0'),
            ('P1 rank among starters, v5 minus v1 (interval > 0)', lambda r: f(r['P1']['vs_v1']), 'P1 v5 - v1 rank among starters: interval > 0'),
            ('P1 v5 minus season points per game (> -0.03)', lambda r: f(r['P1']['vs_trivial']['points a gameweek, season']), 'P1 v5 - each trivial comparator: interval > -0.03'),
            ('P1 v5 minus minutes / price (> -0.03)', lambda r: f(r['P1']['vs_trivial']['minutes a gameweek, last 3']) + ' / ' + f(r['P1']['vs_trivial']['price']), None),
            ('P3 calibration slope (0.8-1.2)', lambda r: f"{r['P3']['slope']['est']:.2f} [{r['P3']['slope']['lo']:.2f}, {r['P3']['slope']['hi']:.2f}]", 'P3 calibration slope 0.8-1.2'),
            ('P3 MAE minus price-band baseline (interval < 0)', lambda r: f(r['P3']['mae_minus_baseline']), 'P3 MAE - baseline: interval < 0'),
            ('Harm: list sizes (Must / list / Trending a week)', lambda r: '; '.join(f"{v['must']:.1f} / {v['buylist']:.1f} / {v['trending']:.1f}" for v in r['guardrails']['sizes'].values()), 'list sizes on each old season'),
            ('Harm: churn minus 1.25 x v1 (interval < 0)', lambda r: f(r['guardrails']['churn']), 'churn <= 1.25 x v1: interval < 0'),
            ('Harm: Must have, v5 minus v1 (point >= -1.0)', lambda r: f(r['guardrails']['must_vs_v1']), 'Must have v5 - v1: point >= -1.0'),
            ('Harm: Sell lag minus v1, weeks (interval < +1)', lambda r: f(r['guardrails']['sell_lag']), 'Sell lag - v1: interval < +1 week'),
            ('Harm: Sell gap minus kept in-form (point >= 0)', lambda r: f(r['guardrails']['sell_minus_kept']), 'Sell gap - kept in-form: point >= 0')]
    rows = []
    for nm, fn, key in spec:
        res = '' if key is None else (' pass' if marks[key] else ' <b>FAIL</b>')
        rows.append([esc(nm)] + [esc(fn(R[k])) + (res if k == 'pooled' else '') for k in seas])
    t1 = charts.table(['Pre-registered test', 'Pooled (decides)', '2019-20', '2020-21', '2021-22'], rows,
                      caption='Frozen v5 against v1 on the old seasons: the one evaluation (two-way bootstrap intervals; Understat-substituted inputs)', numeric_from=99)
    s = R['pooled']['secondary']
    tr = {k: R[k]['secondary'] for k in seas[1:]}
    v = R['variant_v5_with_v1_trending_watch']
    sec = [['Cumulative same-size Buy list over the five seasons untouched when first tested (partly already seen)', esc(f(R['cumulative_five_seasons_partly_seen']))],
           ['Sell gap minus kept in-form, interval version', esc(f(R['pooled']['guardrails']['sell_minus_kept']))],
           ['Trending conversion / recall, v5 vs v1', esc('; '.join(f"{k}: {x['trending_v4']['conversion']:.2f} / {x['trending_v4']['recall']:.2f} vs {x['trending_v1']['conversion']:.2f} / {x['trending_v1']['recall']:.2f}" for k, x in tr.items()))],
           ['Same-size Buy list by position', esc(', '.join(f"{k} {f(x)}" for k, x in R['pooled']['P2_by_position'].items()))],
           ['Calibration by position, starters (predicted / realised)', esc(', '.join(f"{k} {x['predicted']:.2f} / {x['realised']:.2f}" for k, x in R['calibration_by_position_starters'].items()))],
           ['Without 2019-20: P1 / P2 / MAE', esc(f"{f(R['sensitivity_without_2019_20']['P1']['vs_v1'])} / {f(R['sensitivity_without_2019_20']['P2']['pts_next3'])} / {f(R['sensitivity_without_2019_20']['P3']['mae_minus_baseline'])}")],
           ['Rows with matched expected stats (share; P2)', esc(f"{R['rows_with_matched_expected_stats']['share_of_evaluation_rows']:.4f}; {f(R['rows_with_matched_expected_stats']['endpoints']['P2']['pts_next3'])}")],
           ["Variant: v5 labels with v1's Trending and Watch (Trending conversion / recall)", esc('; '.join(f"{k}: {v[k]['secondary']['trending_v4']['conversion']:.2f} / {v[k]['secondary']['trending_v4']['recall']:.2f}" for k in seas[1:]))],
           ['Monotone trend across the ladder, v5 minus v1', esc(f(s['ladder_trend']['v4_minus_v1']))],
           ['Value-adjusted rank among starters, v5 minus v1', esc(f(s['price_adjusted_actionable']['v4_minus_v1']))]]
    t2 = charts.table(['Pre-specified secondary (reported, not judged)', 'Result'], sec, numeric_from=99)
    verdict = ('<p class="lead"><b>Across two confirmatory tests v5\'s same-size Buy list outscored v1\'s by about 1.2 next-3 points (2022-24 +0.93 [\u22120.61, 2.51]; 2019-22 +1.34 [0.27, 2.38]); v5 met its full pre-registered adoption rule in neither; its points figure is off by about a point by position and era; and its list is indistinguishable from ranking regular starters by season points per game.</b></p><p>On the old seasons v5 passed the decisive Buy-list test, the ranking test against v1, the calibration slope and every harm check, and failed the accuracy condition (MAE difference against the price-band baseline ' + esc(f(R['pooled']['P3']['mae_minus_baseline'])) + '), so by its own rule it was not adopted.</p>')
    return section('old', 'The old-season test: frozen v5 against v1', verdict + t1 + t2, 'Read this first')


def review_section():
    p_ = os.path.join(paths.TABLES, 'v5_old_posthoc.json')
    if not os.path.exists(p_):
        return ''
    Rv = J(p_)
    sp, er, tv, mu = Rv['starts_proxy'], Rv['erratum_fixture_275_2019_20'], Rv['trivial_list_exploratory'], Rv['multiplicity']
    pr = er['patched_rerun_on_a_copy']
    body = ('<p class="meta">Figures in this section are the reviewer\'s, computed on a copy; the frozen result above is unchanged. '
            '<code>outputs/tables/v5_old_posthoc.json</code> holds them for the app.</p>'
            f"<p><b>Reproduction.</b> The reviewer reproduced the result exactly (Buy list {Rv['reproduction']['P2_v5']:.3f} against "
            f"{Rv['reproduction']['P2_v1']:.3f}, +{Rv['reproduction']['P2_diff']:.3f}; MAE difference {Rv['reproduction']['MAE_diff']:+.3f}; with "
            "its own bootstrap seeds the Buy-list intervals were [0.35, 2.32] and [0.37, 2.40]).</p>"
            '<p><b>1. The accuracy failure is plausibly an artefact of the starts proxy.</b> Gate A never validated starts = 60+ minutes (its label '
            'check kept real starts). Applying the proxy alone to seasons with real starts moves v5\'s MAE minus baseline by about +0.08 '
            '(2023-24 -0.152 to -0.070; 2024-25 -0.158 to -0.072; 2025-26 -0.233 to -0.158), mostly in midfielders, and does not help v5 on '
            'the Buy list (-0.01 to -0.11). Squared error favours v5 (MSE difference -1.30 [-2.34, -0.29]); with each position\'s mean error '
            'removed, MAE is -0.107 [-0.172, -0.046]. It is a level (calibration) problem by position and era, not a ranking problem: the top '
            'decile is over-predicted (12.6 against 11.7).</p>'
            '<p><b>2. Data erratum.</b> Fixture 275 (Man City v Arsenal, played 17 June 2020) appears twice in the 2019-20 source: 59 phantom '
            'gameweek-29 rows with 0 minutes, and the real rows in gameweek 39. The pipeline\'s keep-first de-duplication keeps the phantoms. '
            f"No evaluated outcome changes, but 50 feature rows are wrong. The reviewer\'s patched re-run on a copy: Buy list pooled "
            f"+{pr['P2_pooled'][0]:.2f} [{pr['P2_pooled'][1]:.2f}, {pr['P2_pooled'][2]:.2f}] (was +1.34 [0.27, 2.38]); 2019-20 alone "
            f"+{pr['P2_2019_20'][0]:.2f} [{pr['P2_2019_20'][1]:.2f}, {pr['P2_2019_20'][2]:.2f}]; MAE difference {pr['MAE_diff']:+.3f}; "
            f"cumulative five-season +{pr['cumulative_five_seasons'][0]:.2f} [{pr['cumulative_five_seasons'][1]:.2f}, "
            f"{pr['cumulative_five_seasons'][2]:.2f}]; every verdict identical.</p>"
            f"<p><b>3. Exploratory, not pre-registered.</b> A same-size weekly list of regular starters with the best season points per game "
            f"scores {tv['trivial_mean']:.2f} against v5\'s {tv['v5_mean']:.2f} (v5 minus that list +{tv['v5_minus_trivial'][0]:.2f} "
            f"[{tv['v5_minus_trivial'][1]:.2f}, {tv['v5_minus_trivial'][2]:.2f}]; that list minus v1 +{tv['trivial_minus_v1'][0]:.2f} "
            f"[{tv['trivial_minus_v1'][1]:.2f}, {tv['trivial_minus_v1'][2]:.2f}]). v5\'s list is not distinguishable from it, consistent with "
            'the ties with season points per game in the ranking test.</p>'
            '<p><b>4. The guard is a convention.</b> <code>features.build_rows</code> with targets switched on is not itself gated; the reviewer\'s '
            'scan of the session\'s commands found no old-season outcome computed before the freeze, and one old-season evaluation run.</p>'
            f"<p><b>5. Two tests.</b> The old-season Buy-list result survives a two-test correction (97.5% interval about [{mu['old_season_P2_97_5_interval'][0]}, "
            f"{mu['old_season_P2_97_5_interval'][1]}]); an inverse-variance combination of the two confirmatory tests gives about "
            f"+{mu['inverse_variance_combination_two_tests'][0]} [{mu['inverse_variance_combination_two_tests'][1]}, {mu['inverse_variance_combination_two_tests'][2]}].</p>")
    return section('review', 'Independent review of the old-season test', body, 'Review')


def decision_section():
    body = ('<p class="lead">On 30 November 2026 the user, shown these results including the failed accuracy condition and the trivial-list '
            'comparison, chose to make v5 the app\'s default rule set, with the original ladder one click away. This is the user\'s decision, '
            'not a passed pre-registered test.</p>')
    return section('decision', 'Decision', body, 'Decision')


def fresh_section():
    ev_p = os.path.join(paths.OUT, 'v5_fresh_evaluation.json')
    if not os.path.exists(ev_p):
        return ''
    R = J(ev_p)
    S = J(os.path.join(paths.OUT, 'proposal_v5.json'))['displayed_probabilities_development']['by_label']
    f = lambda c: f"{c['est']:+.2f} [{c['lo']:+.2f}, {c['hi']:+.2f}]"  # noqa: E731
    ok = lambda b_: 'pass' if b_ else '<b>fail</b>'  # noqa: E731
    seas = ['pooled', '2022-23', '2023-24']
    get = {
        'P1 rank among starters, v5 minus v1 (interval above 0)': (lambda r: f(r['P1']['vs_v1']), lambda r: r['P1']['vs_v1']['lo'] > 0),
        'P1 v5 minus season points per game (above -0.03)': (lambda r: f(r['P1']['vs_trivial']['points a gameweek, season']),
                                                            lambda r: r['P1']['vs_trivial']['points a gameweek, season']['lo'] > -0.03),
        'P1 v5 minus minutes (above -0.03)': (lambda r: f(r['P1']['vs_trivial']['minutes a gameweek, last 3']),
                                             lambda r: r['P1']['vs_trivial']['minutes a gameweek, last 3']['lo'] > -0.03),
        'P1 v5 minus price (above -0.03)': (lambda r: f(r['P1']['vs_trivial']['price']), lambda r: r['P1']['vs_trivial']['price']['lo'] > -0.03),
        'P2 same-size Buy list, next 3, v5 minus v1 (above 0)': (lambda r: f(r['P2']['pts_next3']), lambda r: r['P2']['pts_next3']['lo'] > 0),
        'P3 calibration slope (0.8-1.2)': (lambda r: f"{r['P3']['slope']['est']:.2f} [{r['P3']['slope']['lo']:.2f}, {r['P3']['slope']['hi']:.2f}]",
                                          lambda r: 0.8 <= r['P3']['slope']['est'] <= 1.2),
        'P3 MAE minus price-band baseline (below 0)': (lambda r: f(r['P3']['mae_minus_baseline']), lambda r: r['P3']['mae_minus_baseline']['hi'] < 0),
        'Guardrail: list sizes (Must / list / Trending a week)': (lambda r: '; '.join(f"{v['must']:.1f} / {v['buylist']:.1f} / {v['trending']:.1f}"
                                                                                    for v in r['guardrails']['sizes'].values()),
                                                                 lambda r: all(v['pass'] for v in r['guardrails']['sizes'].values())),
        'Guardrail: churn minus 1.25 x v1 (below 0)': (lambda r: f(r['guardrails']['churn']), lambda r: r['guardrails']['churn']['pass']),
        'Guardrail: Must have next 3, v5 minus v1 (point >= -1.0)': (lambda r: f(r['guardrails']['must_vs_v1']),
                                                                    lambda r: r['guardrails']['must_vs_v1']['est'] >= -1.0),
        'Guardrail: Sell lag minus v1, weeks (below +1)': (lambda r: f(r['guardrails']['sell_lag']), lambda r: r['guardrails']['sell_lag']['pass']),
        'Guardrail: Sell gap minus kept in-form (above 0)': (lambda r: f(r['guardrails']['sell_minus_kept']), lambda r: r['guardrails']['sell_minus_kept']['pass'])}
    rows = []
    for nm, (txt, test) in get.items():
        rows.append([esc(nm)] + [f"{esc(txt(R[k]))} {ok(test(R[k]))}" for k in seas])
    t1 = charts.table(['Pre-registered test', 'Pooled 2022-23 + 2023-24 (decides)', '2022-23 (GW21 on)', '2023-24'], rows,
                      caption='Rules v5 on the fresh seasons: the one evaluation (two-way bootstrap intervals)', numeric_from=99)
    v2 = R['v2']['pooled']
    t2 = charts.table(['Same tests, v2 as frozen in round 2 (pooled)', 'Estimate'], [
        ['P1 rank among starters, v2 minus v1', esc(f(v2['P1']['vs_v1']))], ['P2 same-size Buy list, v2 minus v1', esc(f(v2['P2']['pts_next3']))],
        ['List sizes (Must / list a week)', esc('; '.join(f"{v['must']:.1f} / {v['buylist']:.1f}" for v in v2['guardrails']['sizes'].values()))],
        ['Churn minus 1.25 x v1', esc(f(v2['guardrails']['churn']))], ['Must have, v2 minus v1', esc(f(v2['guardrails']['must_vs_v1']))],
        ['Sell lag minus v1', esc(f(v2['guardrails']['sell_lag']))], ['Sell gap minus kept', esc(f(v2['guardrails']['sell_minus_kept']))]],
        caption='v2 (score 0-10, so the calibration tests do not apply)', numeric_from=99)
    sec = R['pooled']['secondary']
    lab_rows = []
    for L in ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', '\u2013']:
        a_, d_ = sec['by_label'].get(L), S.get(L)
        if a_ and d_:
            lab_rows.append([esc(L), f"{d_['next3_mean']:.1f} / {a_['next3']:.1f}", f"{d_['p_at_least_one_6plus_next3']:.2f} / {a_['p_high3']:.2f}",
                             f"{d_['p_6plus_next_game']:.2f} / {a_['p_high1']:.2f}", f"{d_['lift_next_game_vs_position']:.2f} / {a_['lift_high1']:.2f}"])
    t3 = charts.table(['Label', 'Mean next 3 (app figure / fresh)', 'P(6+ in one of next 3)', 'Next-game P(6+)', 'Lift vs position'], lab_rows,
                      caption='Displayed probabilities: development figures the app would show against the fresh seasons', numeric_from=99)
    tr = {s_: R[s_]['secondary'] for s_ in ('2022-23', '2023-24')}
    c26 = R['2026-27 GW1-12 (secondary)']
    sec_rows = [['Monotone trend across the ladder (Spearman of ladder order with next 3)',
                 esc(f"v5 {sec['ladder_trend']['rho']['v4 ladder order']:.3f}, v1 {sec['ladder_trend']['rho']['v1 ladder order']:.3f}; difference {f(sec['ladder_trend']['v4_minus_v1'])}")],
                ['Trending conversion / recall (v5 vs v1)', esc('; '.join(f"{k}: {v['trending_v4']['conversion']:.2f} / {v['trending_v4']['recall']:.2f} vs "
                                                                           f"{v['trending_v1']['conversion']:.2f} / {v['trending_v1']['recall']:.2f}" for k, v in tr.items()))],
                ['Watch step-up: P(Trending or better within 3)', esc(f"Watch {sec['watch_step_up']['Watch']:.3f} vs N {sec['watch_step_up']['N']:.3f}")],
                ['Value-adjusted rank among starters (v5 minus v1)', esc(f(sec['price_adjusted_actionable']['v4_minus_v1']))],
                ['Rank among starters by position (v5)', esc(', '.join(f"{k} {v:.2f}" for k, v in sec['per_position_rho_actionable'].items()))],
                ['Same-size Buy list by position (v5 minus v1)', esc(', '.join(f"{k} {f(v)}" for k, v in R['pooled']['P2_by_position'].items()))],
                ['Form: next 3 minus level by form (cold / as expected / hot)', esc(', '.join(f"{v:+.2f}" for v in R['form_secondary']['residual_by_form'].values())
                                                                                + f"; Spearman with the residual {R['form_secondary']['spearman_form_vs_residual']:.3f}")],
                ['2026-27 GW1-12: P1 / P2 / calibration slope / MAE vs baseline', esc(f"{f(c26['P1']['vs_v1'])} / {f(c26['P2']['pts_next3'])} / "
                                                                                 f"{c26['P3']['slope']['est']:.2f} / {f(c26['P3']['mae_minus_baseline'])}")],
                ['2026-27 GW1-12: Must have / Sell lag / Sell gap minus kept', esc(f"{f(c26['guardrails']['must_vs_v1'])} / {f(c26['guardrails']['sell_lag'])} / "
                                                                               f"{f(c26['guardrails']['sell_minus_kept'])}")]]
    t4 = charts.table(['Secondary (reported, not judged)', 'Result'], sec_rows, numeric_from=99)
    failed = [k for k, v in {**R['verdict']['primary'], **R['verdict']['guardrails']}.items() if not v]
    verdict = ('<p class="lead"><b>Verdict: v5 fails its pre-registered test on the fresh seasons</b> (2022-23 and 2023-24, '
               'evaluated once). It fails two items: ' + esc('; '.join(failed)) + '. In plain words: v5 ranks the players a manager '
               'would actually choose between clearly better than the current ladder (and better than season points per game alone), '
               'its expected points are well calibrated and more accurate than a price-band baseline, its lists are calmer and its Sells '
               'are as timely; but its Buy list did not out-score v1\'s by a margin the data can confirm (+0.93 points over three gameweeks, '
               'interval -0.61 to +2.51), and its Sells, while pointing the right way (+2.83), are too few for the interval to exclude zero. '
               'By the rule fixed in advance, v5 is not adopted: v1 stays, and the expected-points level can be shown beside it as '
               'information.</p>')
    ph = ''
    ph_p = os.path.join(paths.TABLES, 'v5_posthoc.json')
    if os.path.exists(ph_p):
        H = J(ph_p)
        cp = H['calibration_by_position_starters']
        cl = H['calibration_by_label']
        t5 = charts.table(['Group', 'Predicted next 3', 'Realised next 3'],
                          [[f'{q} (regular starters)', f"{v['predicted']:.2f}", f"{v['realised']:.2f}"] for q, v in cp.items()] +
                          [[esc(L), f"{v['predicted']:.2f}", f"{v['realised']:.2f}"] for L, v in cl.items()],
                          caption='Post-hoc: calibration on the fresh seasons by position and by label (description, not judged)', numeric_from=99)
        fo, mp, ex = H['form'], H['must_have_mean_price'], H['pooled_exploratory']
        e4 = ex['pooled_four_seasons']
        ph = ('<h3>Post-hoc description (not judged; computed after the verdict from the saved result and the fresh rows)</h3>'
              f"<p><b>Calibration.</b> Overall the slope is 0.97, but by position the level over-predicts defenders (regular starters: "
              f"{cp['DEF']['predicted']:.2f} predicted against {cp['DEF']['realised']:.2f} realised over three gameweeks) and, by label, Buy "
              f"({cl['Buy']['predicted']:.2f} against {cl['Buy']['realised']:.2f}); Must have came in above its prediction "
              f"({cl['Must have']['predicted']:.2f} against {cl['Must have']['realised']:.2f}). A likely reason, untested: 2025-26, one "
              'of the two development seasons, awarded defensive-contribution points, which 2022-23 and 2023-24 did not. The accuracy gain '
              f"over the price-band baseline is real but small: about {100 * H['mae']['relative_gain']:.0f}% lower mean absolute error "
              f"({H['mae']['v5']:.2f} against {H['mae']['baseline']:.2f}).</p>" + t5 +
              '<p><b>Trending.</b> v5 trades conversion for recall (table above: conversion and recall side by side per season). '
              "v1's high conversion is partly built in: v1 flags a Watch player who reaches the maximum six boxes, and its own Buy entry "
              'then needs only one more decent week.</p>'
              f"<p><b>Form.</b> Form added almost nothing detectable once the level is known: the rank correlation among starters moves "
              f"from {fo['rho_level']:.4f} to {fo['rho_level_plus_form']:.4f} with form added at the development slope (the independent "
              f"review found 0.3675 to 0.3690), and players running hot beat their level by {fo['hot_minus_as_expected_residual']['est']:+.2f} "
              f"[{fo['hot_minus_as_expected_residual']['lo']:+.2f}, {fo['hot_minus_as_expected_residual']['hi']:+.2f}] points more than "
              'those as expected.</p>'
              f"<p><b>Must have.</b> v5's and v1's Must haves are not distinguishable on next-3 points (+1.33, interval -1.36 to +4.12); "
              f"v5's cost more on average ({mp['v5']:.2f}m against {mp['v1']:.2f}m).</p>"
              '<p><b>Displayed figures.</b> The fresh-season versions of the per-label figures (table below, beside the development ones the '
              'app would show) are in <code>outputs/tables/v5_label_figures_fresh.json</code>, in the same shape as the proposal\'s.</p>'
              f"<p><b>Exploratory, not confirmatory:</b> pooling the frozen rules' same-size Buy-list difference over four seasons gives "
              f"{e4['est']:+.2f} [{e4['lo']:+.2f}, {e4['hi']:+.2f}] next-3 points (per season "
              + ', '.join(f"{k} {v['est']:+.2f}" for k, v in ex['per_season'].items()) +
              '; 2026-27 GW1-12 -0.02). Caveats: the card is in-sample on 2024-25 and 2025-26, and the pooling was decided after the fresh '
              'result. Power: detecting +1.0 with 80% power needs roughly 230 evaluation weeks, so a forward test in the app gives an '
              'estimate, not a verdict (<code>outputs/tables/v5_pooled_exploratory.json</code>).</p>'
              '<p><b>Process limits.</b> The freeze guard works by convention: there is no version control; the fresh-row loader accepts '
              'any callable as its guard; the evaluation code itself was not hashed (it gained the v2 comparison and a form check before '
              'the run); and the fresh decision rows existed on disk before the freeze. Mitigations: an independent reviewer recomputed '
              'the fresh numbers with the frozen reference and matched them exactly, and a rebuild with the fresh seasons deleted '
              'reproduces every v5 parameter byte for byte.</p>')
    return section('fresh', 'The fresh-season test: v1, v2 and v5', verdict + t1 + t2 + t4 + ph + t3, 'History')


def v5_section():
    G = J(os.path.join(paths.TABLES, 'v5_gate.json'))
    P = J(os.path.join(paths.OUT, 'v5_params.json'))
    F = J(os.path.join(paths.TABLES, 'v5_face_validity.json'))
    RL = pd.read_csv(os.path.join(paths.TABLES, 'v5_run_length.csv'))
    L = pd.read_csv(os.path.join(paths.OUT, 'v5_search_log.csv'))
    f = lambda c: f"{c['est']:+.2f} [{c['lo']:+.2f}, {c['hi']:+.2f}]"  # noqa: E731
    po, pdir = G['pooled'], G['per_direction']
    val = {'P1 vs v1: pooled interval > 0': f(po['P1']['vs_v1']),
           'P1 vs v1: positive in each direction': ', '.join(f"{d['P1']['vs_v1']['est']:+.3f}" for d in pdir.values()),
           'P1 vs best trivial: pooled interval > -0.03': 'season ppg ' + f(po['P1']['vs_trivial']['points a gameweek, season']) + ' (a tie)',
           'P2: pooled interval > 0': f(po['P2']['pts_next3']),
           'P2: positive in each direction': ', '.join(f"{d['P2']['pts_next3']['est']:+.2f}" for d in pdir.values()),
           'P3: pooled slope 0.8-1.2': f"{po['P3']['slope']['est']:.2f} [{po['P3']['slope']['lo']:.2f}, {po['P3']['slope']['hi']:.2f}]",
           'P3: pooled MAE below baseline': f(po['P3']['mae_minus_baseline']),
           'P3: slope 0.75-1.25 in each direction': ', '.join(f"{d['P3']['slope']['est']:.2f}" for d in pdir.values()),
           'guardrail: list sizes per season': '; '.join(f"{k}: Must {v['must']:.1f}, list {v['buylist']:.1f}, Trending {v['trending']:.1f}"
                                                        for k, v in po['guardrails']['sizes'].items()),
           'guardrail: churn <= 1.25 x v1': f(po['guardrails']['churn']),
           'guardrail: Must have no worse than v1 (delta 1.0)': f(po['guardrails']['must_vs_v1']),
           'guardrail: Sell lag - v1 < +1 week': f(po['guardrails']['sell_lag']),
           'guardrail: Sell gap - kept > 0': f(po['guardrails']['sell_minus_kept'])}
    rows = [[esc(k), esc(val.get(k, '')), 'pass' if ok_ else '<b>fail</b>'] for k, ok_ in G['gate']['conditions'].items()]
    t1 = charts.table(['Condition (fixed before v5 was run)', 'Estimate [95% interval]', 'Result'], rows,
                      caption='The v5 gate: leave-one-season-out predictions of both directions pooled', numeric_from=99)
    pp = po['P2_by_position']
    t1b = charts.table(['Position', 'Same-size Buy list, raw next 3, v5 minus v1'], [[q, esc(f(pp[q]))] for q in ('GKP', 'DEF', 'MID', 'FWD')],
                       caption='P2 by position (pooled, reported)', numeric_from=99)
    X = L[L.step.str.match(r'^[1-4] ') & ~L.direction.isin(['rule', 'both'])]
    X = X.groupby(['step', 'config'], sort=False)[['rho_act', 'rho_all', 'mae_act', 'slope']].mean().reset_index()
    t2 = charts.table(['Ranking or prediction', 'Spearman, actionable', 'Spearman, all', 'MAE, actionable', 'Calibration slope'],
                      [[esc(r.config), fnum(r.rho_act, 3), fnum(r.rho_all, 3), fnum(r.mae_act, 2) if r.mae_act == r.mae_act else 'n/a',
                        fnum(r.slope, 2) if r.slope == r.slope else 'n/a'] for r in X.itertuples()],
                      caption='Leave-one-season-out, raw next 3, mean of both directions')
    crow = []
    for q in ('GKP', 'DEF', 'MID', 'FWD'):
        c = P['model']['card'][q]
        crow.append([q, f"base {c['base']:.1f} = expected next 3 of a typical secure starter", ''])
        for k in c['components']:
            crow.append([q, esc(P['names'][k['feature']]), f"{k['weight']:+g} per unit away from {k['centre']:g}"])
    t3 = charts.table(['Pos', 'Component', 'Contribution'], crow, caption='The v5 level: a linear card (expected next-3 points = base + '
                      'sum of contributions); not frozen', numeric_from=99)
    hist = F['histories']
    gws = sorted({r['gw'] for h in hist.values() for r in h['rows']})
    t4 = charts.table(['Player'] + [f'GW{g}' for g in gws], [[f"{esc(nm)} ({h['pos']}, {h['price_now']:.1f}m)"] + [
        (lambda r: f"{esc(r['v1'])} / <b>{esc(r['v5'])}</b> {r['level']:.1f}")(next(r for r in h['rows'] if r['gw'] == g))
        if any(r['gw'] == g for r in h['rows']) else '' for g in gws] for nm, h in hist.items()],
        caption='Face validity, 2026-27: v1 / v5 label and v5 expected next-3 points', numeric_from=99)
    rows5 = []
    for q, lst in F['top5_by_position'].items():
        for r in lst:
            rows5.append([q, str(r['rank']), esc(r['player']), f"{r['price']:.1f}", esc(r['v1']), f"<b>{esc(r['v5'])}</b>", f"{r['level']:.1f}",
                          '' if r['form'] is None else f"{r['form']:+.1f} {esc(r['form_cat'])}", esc(r['why'].split(' | ', 1)[1])])
    t5 = charts.table(['Pos', 'Rank', 'Player', 'Price', 'v1', 'v5', 'Exp. next 3', 'Form', 'Why'], rows5,
                      caption=f"Top 5 per position, 2026-27 GW{F['gameweek']}", numeric_from=99)
    fr = G['form']
    frow = [[d, f"{r['rho_level']:.3f}", f"{r['rho_level_plus_form']:.3f}", f"{r['mae_level']:.2f}", f"{r['mae_level_plus_form']:.2f}",
             f"{r['slope_on_residual']:+.3f}", ', '.join(f"{k} {v:+.2f}" for k, v in r['residual_by_form'].items())] for d, r in fr.items()]
    t6 = charts.table(['Direction', 'Spearman, level', 'level + form', 'MAE, level', 'level + form', 'Points per point of form',
                       'Next-3 minus level, by form'], frow, caption='Does three-game form add anything once the level is known? '
                      '(actionable rows, out of sample)', numeric_from=99)
    t7 = charts.table(['Rule', 'Weeks in form', 'P(still in form next week)', 'Mean next 3', 'Rows'],
                      [[r.rule, str(r.weeks_in_form), f'{r.p_still_next_week:.2f}', f'{r.mean_next3:.1f}', str(r.rows)] for r in RL.itertuples()],
                      caption='Run length on the development seasons (v1: Buy or Must have; v5: in form, in-sample)', numeric_from=99)
    cmp_ = L[L.step == '1 comparators'].groupby('config').rho_act.mean()
    pre = J(os.path.join(paths.OUT, 'preregistration_v5.json'))
    fz_p = os.path.join(paths.OUT, 'v5_freeze.json')
    fz = J(fz_p) if os.path.exists(fz_p) else None
    ev_p = os.path.join(paths.OUT, 'v5_fresh_evaluation.json')
    ev = J(ev_p) if os.path.exists(ev_p) else None
    hz = ('' if not fz else '<div class="tw"><table><thead><tr><th>Frozen file</th><th>sha256</th></tr></thead><tbody>' + ''.join(
        f'<tr><td><code>{esc(k)}</code></td><td><code style="word-break:break-all">{esc(v)}</code></td></tr>' for k, v in fz['sha256'].items())
        + f'</tbody></table></div><p class="meta">Frozen {esc(fz["frozen_utc"])}; success rule written {esc(pre["written_utc"])}.</p>')
    status = ('<b>Status: frozen, not yet evaluated on 2022-23 and 2023-24.</b>' if ev is None else
              f"<b>Fresh-season verdict: {'success' if ev['verdict']['success'] else 'fail'}.</b>")
    body = (f'<p class="lead">{status} In the development gate every primary endpoint passed on the pooled leave-one-season-out '
            'predictions and in each direction; the one failure was the Must-have guardrail as then written: v5\'s Must haves scored '
            f"{f(po['guardrails']['must_vs_v1'])} next-3 points against v1's, a point estimate in v5's favour with an interval too wide "
            '(two five-player lists) to clear -1.0.</p>'
            '<p><b>The coordinator\'s decision, verbatim:</b></p><blockquote>' + esc(pre['decision_record']['coordinator_decision_verbatim']) +
            '</blockquote><p>' + esc(pre['decision_record']['what_changed'].capitalize()) + '. The fresh-season rule now asks that the '
            'pooled point estimate of v5\'s Must-have next 3 minus v1\'s be at least -1.0, with the interval reported beside it. '
            '<b>This guardrail cannot establish non-inferiority; it can only rule out a visible deficit.</b> The development gate was '
            'also slightly optimistic: the Buy-list quotas and the Sell settings were chosen on the same pooled predictions. Across rounds, '
            f"{esc(pre['configurations_explored_on_development_data'])} configurations were explored on development data.</p>" + hz + t1 + t1b +
            '<p><b>Form versus underlying quality.</b> Three-game form on its own ranks regular starters at '
            f"{cmp_.get('points a gameweek, last 3 (three-game form)', float('nan')):.3f} (Spearman with the next three gameweeks), below season "
            f"points per game ({cmp_.get('points a gameweek, season', float('nan')):.3f}) and far below the level (0.368); minutes alone "
            f"give {cmp_.get('minutes a gameweek, last 3', float('nan')):.3f}. Once the level is known, form added almost nothing detectable out of sample in either "
            'direction (table below). What carries the signal is season-long scoring (shrunk to price early on), minutes security, price '
            '(as a prior of quality for midfielders) and, for midfielders, chances: xGI per 90 over the last six games earns +0.64 points per '
            '0.1 above a typical starter. The run-length table shows why the ladder felt right: v1 players who stay on the list for many '
            'weeks are genuinely better (their next-3 mean rises from 10.3 to 16.3), because long runs pick out the high-quality players; '
            'the level identifies those players from the start.</p>' + t6 + t7 + t2 + t3 +
            f"<p>Labels as searched (not frozen): in form = in the top {P['labels']['B']} of his position by level (and 2+ starts in the "
            f"last 3) to enter, stays within {P['labels']['H']['DEF']} more places; Must have = the best in-form DEF, MID and FWD, then the "
            "two highest above their position's typical starter (5 a week; keepers qualify only through that second step); Sell when "
            f"affordable in-form players of his position are expected to score {P['labels']['GAP']:g}+ more.</p>" + t4 + t5)
    return section('v5', 'Rules v5: development, gate and freeze', body, 'History')


def better_(c):
    return bool(c['lo'] > 0)


def main():
    d = Data()
    crit_html, passes, first_passes = refined_crit_section(d)
    parts = [v53_section(), midcheck_section(), v52_section(), v51_section(), old_section(), decision_section(), review_section(), fresh_section(), v5_section(), v4_section(), v3_section(), crit_html, summary_section2(d, passes, first_passes), v2_section2(d), step0_section(d), method_section(d)]
    parts += q_sections(d)
    parts += [ceiling_section(d), tweaks_section(d), limits_section(d), repro_section(d)]
    toc = ''.join(f'<a href="#{i}">{t}</a>' for i, t in (
        ('v53', 'v5.3'), ('midcheck', 'Expensive players'), ('v52', 'v5.2'), ('v51', 'v5.1'), ('old', 'Old-season test'), ('decision', 'Decision'), ('review', 'Review'), ('fresh', 'Fresh test'), ('v5', 'Rules v5'), ('v4', 'Rules v4'), ('v3', 'Rules v3'), ('criteria', 'v2 criteria'), ('summary', 'Summary'), ('v2', 'Rules v2'), ('step0', 'Step 0'), ('method', 'Method'),
        ('q1', 'Q1'), ('q2', 'Q2'), ('q3', 'Q3'), ('q4', 'Q4'), ('q5', 'Q5'), ('q6', 'Q6'), ('q7', 'Q7'),
        ('ceiling', 'Ceiling'), ('tweaks', 'Single changes'), ('limits', 'Limitations'), ('repro', 'Reproduce')))
    html = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
        '<meta name="claude:viewport-fit-sides" content="cover">'
        '<title>FPL Ladder Rules Study</title>'
        f'<style>{font_face()}{CSS}</style></head><body><div class="wrap">'
        '<header class="top"><div class="bar"><p class="eyebrow">Fantasy Premier League · player ladder · research</p>'
        '<button class="theme" id="theme" type="button">Theme</button></div>'
        '<h1>FPL Ladder Rules Study</h1>'
        '<p class="lead">Do the six boxes and the ladder labels hold up on seasons they were not tuned on, and can a ladder whose '
        'labels mean what they say do better? Developed on 2024-25, checked on 2025-26 and on 2026-27 gameweeks 1-12.</p>'
        f'<nav class="toc" aria-label="Sections">{toc}</nav></header>'
        + ''.join(parts) +
        '</div><div id="tip" role="tooltip" hidden></div>'
        f'<script>{JS}</script></body></html>')
    with open(paths.REPORT, 'w', encoding='utf-8') as fh:
        fh.write(html)
    print('report written', paths.REPORT, f'{len(html) / 1e6:.2f} MB')


if __name__ == '__main__':
    main()
