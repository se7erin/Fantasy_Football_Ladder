"""Run every analysis and write the tables (outputs/tables/*.csv) and the selections made on 2024-25
(outputs/selections.json).  The v2 proposal and the head-to-head are built by proposal.py from these."""
import json
import os
import time

import numpy as np
import pandas as pd

from . import boot, ceiling, common, paths, proposal, q_boxes, q_labels, v21eval, v2eval, v2spec

B_MAIN = int(os.environ.get('LADDER_BOOT', boot.B_DEFAULT))
B_SLOW = int(os.environ.get('LADDER_BOOT_SLOW', 200))


def save(df, name):
    df.to_csv(os.path.join(paths.TABLES, name + '.csv'), index=False, float_format='%.4f')


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if callable(o):
        return None
    return str(o)


def main():
    paths.ensure(paths.TABLES, paths.FIGS)
    t0 = time.time()
    D = common.load().sort_values(['season', 'element', 'g']).reset_index(drop=True)
    D['buy_within3'] = q_labels.future_in(D, D.v1)
    sel = {'bootstrap_replicates': {'main': B_MAIN, 'slow_path': B_SLOW}, 'eval_from_gw': common.EVAL_FROM}
    lab, counts = q_labels.v1_tables(D, B_MAIN)
    save(lab, 'v1_labels')
    save(counts, 'v1_label_counts')
    print('v1 tables', round(time.time() - t0), 's', flush=True)
    r, d, alt, s1 = q_labels.q1(D, B_MAIN)
    save(r, 'q1_rows')
    save(d, 'q1_diffs')
    save(alt, 'q1_alternatives')
    sel['Q1'] = s1
    print('Q1', round(time.time() - t0), 's', flush=True)
    T2, c2, s2 = q_labels.q2(D, B_MAIN)
    save(T2, 'q2_trending')
    save(c2, 'q2_comparisons')
    sel['Q2'] = s2
    print('Q2', round(time.time() - t0), 's', flush=True)
    r3, c3 = q_labels.q3(D, B_MAIN)
    save(r3, 'q3_groups')
    save(c3, 'q3_pairs')
    print('Q3', round(time.time() - t0), 's', flush=True)
    r4, t4, re4 = q_labels.q4(D, B_MAIN)
    save(r4, 'q4_hold_groups')
    save(t4, 'q4_hold_next_week')
    save(re4, 'q4_reentry')
    print('Q4', round(time.time() - t0), 's', flush=True)
    G5, c5, s5, grid = q_labels.q5(D, B_MAIN)
    save(G5, 'q5_grid')
    save(c5, 'q5_vs_v1')
    sel['Q5'] = s5
    print('Q5', round(time.time() - t0), 's', flush=True)
    r6, p6 = q_labels.q6(D, B_MAIN)
    save(r6, 'q6_ex_sell')
    save(p6, 'q6_persistence')
    print('Q6', round(time.time() - t0), 's', flush=True)
    w7, m7a, W = q_boxes.q7a(D, B_SLOW)
    save(w7, 'q7a_fitted_weights')
    save(m7a, 'q7a_metrics')
    sel['Q7a'] = {'weights': W}
    mods, m7b, l7b = q_boxes.q7b(D, B_SLOW)
    save(m7b, 'q7b_candidates')
    save(l7b, 'q7b_ladder')
    sel['Q7b'] = {'candidates': [{k: v for k, v in m.items() if k != 'with'} for m in mods]}
    print('Q7ab', round(time.time() - t0), 's', flush=True)
    m7c, eq7c, luck, reg = q_boxes.q7c(D, B_SLOW)
    save(m7c, 'q7c_graded')
    save(eq7c, 'q7c_same_size_lists')
    save(luck, 'q7c_overperformance')
    save(reg, 'q7c_regression')
    sig = q_boxes.signals(D)
    save(sig, 'q7_signals')
    dm = q_boxes.q7d(D, B_SLOW)
    save(dm, 'q7d_demand_deciles')
    tm = q_boxes.top_managers(D, B_MAIN)
    save(tm, 'q7d_top_managers')
    e7 = q_boxes.q7e(D, B_MAIN)
    save(e7, 'q7e_other')
    print('Q7', round(time.time() - t0), 's', flush=True)
    cr, cl, cinfo, _ = ceiling.evaluate(D, B=B_MAIN)
    save(cr, 'ceiling_scores')
    save(cl, 'ceiling_lists')
    sel['ceiling'] = cinfo
    print('ceiling', round(time.time() - t0), 's', flush=True)
    with open(os.path.join(paths.OUT, 'selections.json'), 'w') as fh:
        json.dump(sel, fh, indent=1, default=_json_default)
    proposal.main(D, sel, mods, grid)
    print('single-change proposal', round(time.time() - t0), 's', flush=True)
    v2eval.main()          # the first v2 under the first criteria (record)
    v21eval.main()         # the revised v2 under the refined criteria
    v2spec.main()
    print('done', round(time.time() - t0), 's', flush=True)


if __name__ == '__main__':
    main()
