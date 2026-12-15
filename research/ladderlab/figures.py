"""Standalone PNG figures for outputs/figures/ (the report draws its own themed inline versions)."""
import json
import os

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from . import paths  # noqa: E402

COL = {'2024-25': '#7b8a82', '2025-26': '#257de0', '2026-27': '#e24d8b', 'v1': '#7b8a82', 'v2': '#257de0'}
MK = {'2024-25': 'o', '2025-26': 'o', '2026-27': 'D', 'v1': 'o', 'v2': 'o'}
ORDER = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N', '–']


def _style(ax, title, xlabel=None, ylabel=None):
    ax.set_title(title, loc='left', fontsize=11, color='#0f1d16')
    for sp in ('top', 'right'):
        ax.spines[sp].set_visible(False)
    ax.spines['left'].set_color('#c2c2c2')
    ax.spines['bottom'].set_color('#c2c2c2')
    ax.tick_params(colors='#5a6e63', labelsize=9)
    ax.grid(axis='x', color='#e7e7e7', linewidth=0.8)
    ax.set_axisbelow(True)
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=9, color='#5a6e63')
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=9, color='#5a6e63')


def dot_ci(ax, labels, series):
    """series: {name: {label: (mean, lo, hi)}}; rows = labels top to bottom."""
    n = len(series)
    for j, (nm, d) in enumerate(series.items()):
        off = (j - (n - 1) / 2) * 0.22
        for i, L in enumerate(labels):
            if L not in d:
                continue
            m, lo, hi = d[L]
            y = len(labels) - 1 - i + off
            ax.plot([lo, hi], [y, y], color=COL[nm], lw=2, solid_capstyle='round')
            face = 'white' if nm in ('2024-25', 'v1') else COL[nm]
            ax.plot([m], [y], marker=MK[nm], ms=7, mfc=face, mec=COL[nm], mew=2, ls='none', label=nm if i == 0 else None)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(list(reversed(labels)), fontsize=9)
    ax.axvline(0, color='#c2c2c2', lw=1)


def main():
    out = paths.FIGS
    paths.ensure(out)
    t = lambda n: pd.read_csv(os.path.join(paths.TABLES, n + '.csv'))  # noqa: E731
    # 1 v1 labels, band-adjusted next 3, by season
    v = t('v1_labels')
    v = v[(v.horizon == 3) & (v.kind == 'band')]
    labs = ['Must have', 'Buy', 'Trending', 'Watch', 'Hold', 'Sell', 'N']
    ser = {s: {r.group: (r.mean, r.lo, r.hi) for r in v[v.season == s].itertuples()} for s in paths.SEASONS}
    fig, ax = plt.subplots(figsize=(7, 4))
    dot_ci(ax, labs, ser)
    _style(ax, 'v1 labels: next-3 points beyond position and price', 'band-adjusted next-3 points')
    ax.legend(frameon=False, fontsize=8, loc='lower right')
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'v1_labels_price_adjusted_next3.png'), dpi=150)
    plt.close(fig)
    # 2 v1 vs v2 per label, both holdouts
    lt = t('v21_label_table')
    for s in (paths.HOLD1, paths.HOLD2):
        x = lt[(lt.season == s) & (lt.metric == 'band3')]
        ser = {rk: {r.label: (r.mean, r.lo, r.hi) for r in x[x.rules == rk].itertuples()} for rk in ('v1', 'v2')}
        fig, ax = plt.subplots(figsize=(7, 4.2))
        dot_ci(ax, ORDER, ser)
        _style(ax, f'v1 against v2: next-3 points beyond position and price, {s}', 'band-adjusted next-3 points')
        ax.legend(frameon=False, fontsize=8, loc='lower right')
        fig.tight_layout()
        fig.savefig(os.path.join(out, f'v1_v2_price_adjusted_next3_{s}.png'), dpi=150)
        plt.close(fig)
    # 3 level buckets
    lv = t('v21_level')
    lb = lv[lv.kind == 'bucket']
    order = ['level 0-1', 'level 2-3', 'level 4-5', 'level 6-7', 'level 8-10']
    fig, ax = plt.subplots(figsize=(6, 3.6))
    for s in paths.SEASONS:
        z = lb[lb.season == s].set_index('label').reindex(order)
        ax.errorbar(range(5), z.next3, yerr=[z.next3 - z.lo, z.hi - z.next3], color=COL[s], marker=MK[s], ms=6, lw=2, capsize=0,
                    mfc='white' if s == paths.DEV else COL[s], label=s)
    ax.set_xticks(range(5))
    ax.set_xticklabels([o.replace('level ', '') for o in order])
    _style(ax, 'v2 level orders next-3 points', 'level', 'mean next-3 points')
    ax.grid(axis='y', color='#e7e7e7')
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'v2_level_next3.png'), dpi=150)
    plt.close(fig)
    # 4 replacement gaps
    g = t('v21_gaps')
    g = g[(g.stat == 'gap3_mean') & (g.delta == 0.5)]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    rows = [(s, rk, L) for s in paths.SEASONS for rk in ('v1', 'v2') for L in ('Sell', 'Hold')]
    for i, (s, rk, L) in enumerate(rows):
        x = g[(g.season == s) & (g.rules == rk) & (g.label == L)]
        if x.empty:
            continue
        x = x.iloc[0]
        y = len(rows) - 1 - i
        ax.plot([x.lo, x.hi], [y, y], color=COL[rk], lw=2)
        ax.plot([x['mean']], [y], 'o', ms=7, mfc='white' if rk == 'v1' else COL[rk], mec=COL[rk], mew=2)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([f'{s} {rk} {L}' for s, rk, L in reversed(rows)], fontsize=8)
    ax.axvline(0, color='#c2c2c2', lw=1)
    ax.axvline(4, color='#e7e7e7', lw=1)
    _style(ax, 'Sell/Hold: affordable Buys minus the player, next 3 (+0.5m)', 'points (0 = a free transfer breaks even; 4 = a -4 hit)')
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'sell_hold_replacement_gap.png'), dpi=150)
    plt.close(fig)
    # 5 Q5 grid frontier
    G = t('q5_grid')
    with open(os.path.join(paths.OUT, 'selections.json')) as fh:
        s5 = json.load(fh)['Q5']
    fig, axs = plt.subplots(1, 2, figsize=(9, 3.6), sharey=False)
    for ax, s in zip(axs, (paths.DEV, paths.HOLD1)):
        x = G[G.season == s]
        ax.scatter(x.size_per_week, x.band3, s=10, color='#7b8a82', alpha=0.5)
        v1 = x[x.rule_id == s5['v1_rule_id']].iloc[0]
        ch = x[x.rule_id == s5['chosen_rule_id']].iloc[0]
        ax.scatter([v1.size_per_week], [v1.band3], s=50, color='#257de0', label='v1', zorder=3)
        ax.scatter([ch.size_per_week], [ch.band3], s=50, marker='D', color='#e24d8b', label='chosen on 2024-25', zorder=3)
        _style(ax, s, 'Buy list per week', 'band-adjusted next 3')
        ax.grid(axis='y', color='#e7e7e7')
    axs[0].legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'q5_entry_stay_grid.png'), dpi=150)
    plt.close(fig)
    # 6 Q7d demand deciles
    dd = t('q7d_demand_deciles')
    fig, axs = plt.subplots(1, 2, figsize=(9, 3.4))
    for ax, meas in zip(axs, ('transfers in / all managers', 'net transfers / all managers')):
        for s in paths.SEASONS:
            z = dd[(dd.measure == meas) & (dd.season == s)].sort_values('decile')
            ax.plot(z.decile, z.band3, color=COL[s], marker=MK[s], ms=5, lw=2, mfc='white' if s == paths.DEV else COL[s], label=s)
        _style(ax, meas, 'decile (1 = lowest)', 'band-adjusted next 3')
        ax.axhline(0, color='#c2c2c2', lw=1)
        ax.grid(axis='y', color='#e7e7e7')
    axs[0].legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, 'q7d_demand_deciles.png'), dpi=150)
    plt.close(fig)
    print('figures written to', out)


if __name__ == '__main__':
    main()
