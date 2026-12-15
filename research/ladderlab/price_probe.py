"""Replay a frozen public GW16 feature sample without any manager records or API access."""
import pandas as pd

from . import replay_training, rotation
from .forecast import OUTPUT


def probe(train, sample):
    bruno = sample[sample.player == 'B.Fernandes']
    tests = [sample.assign(case='observed')]
    for price in (6.6, 8.1, 9.5, 10.5, 11., 11.5):
        tests.append(bruno.assign(price_g=price, case='substituted'))
    test = pd.concat(tests, ignore_index=True)
    for price, col in [(True, 'priced'), (False, 'unpriced')]:
        pred = rotation.fit_predict(train, test, use_price=price)
        test[col] = pred.rot_points
    return test[['player', 'case', 'price_g', 'lead', 'priced', 'unpriced']]


def main():
    sample = pd.read_csv(OUTPUT / 'price_probe_inputs.csv', float_precision='round_trip')
    out = probe(replay_training.training('2026-27'), sample)
    out.to_csv(OUTPUT / 'price_probe.csv', index=False, float_format='%.6f')
    print(out.groupby(['player', 'case', 'price_g'])[['priced', 'unpriced']].sum().round(2))


if __name__ == '__main__':
    main()
