import numpy as np
import pytest

from gold_observatory.economic_direction_model import EconomicDirectionForest
from gold_observatory.native_distribution import sample_paths


def test_direction_learning_keeps_asset_and_candle_path_probabilities_consistent():
    rng = np.random.default_rng(37)
    x = rng.normal(size=(160, 5))
    assets = np.repeat([0, 1], 80)
    labels = np.where(x[:, 0] > 0, 2, 0)
    paths = np.zeros((160, 7))
    paths[:, 0] = assets * 10
    paths[:, 2] = paths[:, 0] + np.where(labels == 2, 1, -1)
    paths[:, 1] = paths[:, 0]
    paths[:, 3:] = paths[:, 2, None]
    forest = EconomicDirectionForest(n_estimators=12, max_depth=4,
                                     min_samples_leaf=8, random_state=37, n_jobs=1)
    forest.fit(x, paths, labels, assets)
    for asset in [0, 1]:
        view = forest.for_asset(asset)
        w, p = view.weights(view.model.apply(x[:1])[0], .7)
        assert np.isclose(w.sum(), 1)
        assert np.isclose(p.sum(), 1)
        assert np.all(view.paths[:, 0] == asset * 10)
        implied = np.where(view.paths[:, 2] > view.paths[:, 0], 2, 0)
        assert np.allclose(p, np.bincount(implied, weights=w, minlength=3))
        draws = sample_paths(view.paths, w)
        assert np.all(draws[:, 0] == asset * 10)
    with pytest.raises(ValueError):
        forest.for_asset(2)


def test_direction_model_rejects_mark_direction_mislabeled_as_own_open_body():
    x = np.zeros((40, 3))
    paths = np.ones((40, 7)) * 10
    paths[:, 2] = 9  # Positive return from mark, red own-open candle.
    with pytest.raises(ValueError, match='disagree'):
        EconomicDirectionForest(n_estimators=2).fit(x, paths, np.full(40, 2),
                                                   np.zeros(40))
