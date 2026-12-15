"""Rebuild the published rotation training rows from pinned historical CSVs only."""
from io import StringIO

import pandas as pd

from . import features, forecast, paths


def training(season):
    parts = []
    for prior in paths.VAASTAV_SEASONS:
        if prior >= season:
            continue
        rows, _ = features.build_rows(prior)
        # Replicate the processed CSV round trip, including float parsing, in memory.
        rows = pd.read_csv(StringIO(rows.to_csv(index=False)), low_memory=False)
        start = features.EVAL_FROM_SEASON.get(prior, features.EVAL_FROM)
        eligible = rows[rows.pts_next3.notna() & rows.g.ge(start)]
        parts.append(forecast.training_rows(eligible, horizon=6))
    return pd.concat(parts, ignore_index=True)
