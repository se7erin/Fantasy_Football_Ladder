"""Entry point: python -I run.py <step> [...]   (run_all.sh calls the steps in order with the venv's python).

Steps: download, snapshot, prereg, build, replicate, analyse, v3, v4, v5, report, all.  Explicit only: fresh (v3's
evaluation; never run, v3 retired), fresh5 (the one v5 evaluation on 2022-23 + 2023-24, which has run; it refuses
unless the frozen files hash to v5eval.FROZEN) posthoc5 (post-hoc description of the fresh result, not judged) and old (Understat substitute and the old seasons'
feature rows; no outcomes or labels, which only ladderlab/v5oldeval.py computes after its hash check).
-I keeps the interpreter isolated; this file adds only its own folder to sys.path.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main(argv):
    step = argv[0] if argv else 'all'
    if step in ('download', 'all'):
        from ladderlab import download
        download.main()
    if step in ('snapshot',):                      # explicit only: freezes the app's current cache into data/raw/2026-27
        from ladderlab import snapshot_current
        snapshot_current.main()
    if step in ('prereg', 'all'):                  # writes outputs/preregistration.json once; later runs only verify it
        from ladderlab import prereg
        prereg.main()
        prereg.main2()
        prereg.main3()
        prereg.main5()
    if step in ('build', 'all'):
        from ladderlab import build
        build.main()
        build.main_fresh()
    if step in ('replicate', 'all'):
        from ladderlab import replicate
        replicate.main()
    if step in ('analyse', 'all'):
        from ladderlab import analyse
        analyse.main()
    if step in ('v3', 'all'):                      # v3 search (logged), spec, schedule drift, in-sample dry run
        from ladderlab import common, schedule, v3eval, v3search, v3spec
        schedule.main(common.load())
        v3search.main()
        v3spec.main()
        v3eval.main_dev()
        v3eval.examples()
    if step in ('v4', 'all'):                      # v4 search, leave-one-season-out gate (failed: not frozen), face validity
        from ladderlab import v4, v4search
        v4search.main()
        v4.face_validity()
    if step in ('v5', 'all'):                      # v5 search, pooled gate (failed on the Must-have guardrail), display tables
        from ladderlab import v5, v5search
        v5search.main()
        v5.face_validity()
        v5.run_length()
        from ladderlab import v5spec
        v5spec.main()
    if step in ('fresh5',):                        # explicit only, once, after the coordinator's reply; refuses unless frozen hashes match
        from ladderlab import v5eval
        v5eval.main_fresh()
    if step in ('old',):                           # explicit only: Understat substitute (manifest, validation) and the old seasons' FEATURE rows
        from ladderlab import build, understat, understat_check
        understat.manifest()
        understat_check.main()
        build.main_old()
    if step in ('old5',):                          # explicit only, once, after the coordinator's reply; refuses unless every hash matches
        from ladderlab import v5oldeval
        v5oldeval.main()
    if step in ('posthoc5',):                      # explicit only: post-hoc description of the fresh result (not judged)
        from ladderlab import v5posthoc
        v5posthoc.main()
    if step in ('fresh',):                         # explicit only, once, after the coordinator's go-ahead
        from ladderlab import v3eval
        v3eval.main_fresh()
    if step in ('report', 'all'):
        from ladderlab import figures, report
        figures.main()
        report.main()


if __name__ == '__main__':
    main(sys.argv[1:])
