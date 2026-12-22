"""The v5.3 label tiers (Must have, Buy, Trending, Watch, Hold, Sell, N, –) on another expected-points level.

The reference files in v5ref/ are frozen and stay byte for byte as they are.  load(level) executes those same files a
second time as a private package and gives that copy a different level function, so the frozen modules everyone else
imports are never touched.  Used for the fixture-aware level of the default rules (v5.py) and for the combined score
(combined.py)."""
import importlib
import importlib.util
import os
import sys

REF = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v5ref')


class Tiers:
    def __init__(self, base, rules):
        self._base, self._rules = base, rules

    def ladder(self, rows):
        """[(the v5rules row, the v5_3rules row)] for the input rows, in order."""
        return list(zip(self._base.ladder(rows), self._rules.ladder(rows)))


def load(tag, level):
    """level(row) -> (tenths, parts), as v5rules.level."""
    name = '_v5ref_' + tag
    spec = importlib.util.spec_from_file_location(name, os.path.join(REF, '__init__.py'), submodule_search_locations=[REF])
    pkg = importlib.util.module_from_spec(spec)
    sys.modules[name] = pkg
    spec.loader.exec_module(pkg)
    base = importlib.import_module(name + '.v5rules')
    rules = importlib.import_module(name + '.v5_3rules')
    base.level = level
    base.why = lambda *a, **k: ''                   # the app writes its own reasons
    return Tiers(base, rules)
