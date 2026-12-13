"""Learn literal candle direction directly; retain coherent, same-asset paths."""
import numpy as np

from .native_distribution import DistributionForest


class EconomicDirectionForest:
    def __init__(self, **parameters):
        self.parameters = parameters

    def fit(self, x, paths, labels, assets):
        from sklearn.ensemble import ExtraTreesClassifier
        x = np.asarray(x, dtype='float32')
        paths = np.asarray(paths, dtype='float32')
        labels = np.asarray(labels, dtype='int8')
        assets = np.asarray(assets, dtype='int8')
        if (len(x) != len(paths) or len(x) != len(labels) or len(x) != len(assets)
                or paths.shape != (len(x), 7) or not np.isfinite(x).all()
                or not np.isfinite(paths).all() or not np.isin(labels, [0, 1, 2]).all()):
            raise ValueError('Invalid direction/path training rows')
        implied = np.where(paths[:, 2] > paths[:, 0], 2,
                           np.where(paths[:, 2] < paths[:, 0], 0, 1))
        if not np.array_equal(implied, labels):
            raise ValueError('Native body labels and intact donor paths disagree')
        # No class balancing: empirical class frequencies remain probability mass.
        self.model = ExtraTreesClassifier(**self.parameters).fit(x, labels)
        self.x, self.paths, self.labels, self.assets = x, paths, labels, assets
        return self

    def for_asset(self, asset):
        ids = np.flatnonzero(self.assets == asset)
        if not len(ids):
            raise ValueError('No native donors for this asset')
        view = DistributionForest(**self.parameters)
        view.model = self.model
        view.x, view.paths, view.labels = self.x[ids], self.paths[ids], self.labels[ids]
        leaves = self.model.apply(self.x)
        view.members = []
        # Shared tree partitions, but no BTC path is substituted for a PAXG path.
        for j in range(leaves.shape[1]):
            nodes = np.unique(leaves[:, j])
            members = {}
            for node in nodes:
                local = np.flatnonzero(leaves[ids, j] == node)
                # An asset absent in a leaf falls back to its own training prior.
                members[int(node)] = local if len(local) else np.arange(len(ids))
            view.members.append(members)
        return view
