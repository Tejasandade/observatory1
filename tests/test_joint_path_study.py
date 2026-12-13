import numpy as np

from gold_observatory.joint_path_study import dataset, colour, expand, tube, calibrate_tube, path_scores


def rows(n=1000):
    dtype = [(k, 'i8' if k.endswith('_us') else 'f8') for k in
             ('start_us', 'end_us', 'open', 'high', 'low', 'close', 'volume')]
    a = np.zeros(n, dtype=dtype); a['start_us'] = np.arange(n, dtype='int64')*60_000_000
    a['end_us'] = a['start_us']+60_000_000
    a['open'] = 100+np.sin(np.arange(n)/10); a['close'] = a['open']+.1
    a['low'] = a['open']-.2; a['high'] = a['close']+.2; a['volume'] = 100
    return a


def test_joint_features_stop_before_future_path_and_own_open():
    a = rows(); before = dataset(a); pos = int(before['origins'][0]//60_000_000)
    changed = a.copy()
    for key in ('open', 'high', 'low', 'close'): changed[key][pos+4:pos+10] += 5
    after = dataset(changed)
    assert np.array_equal(before['x'][0], after['x'][0])
    assert before['mark'][0] == after['mark'][0]
    assert np.allclose(after['actual_path'][0]-before['actual_path'][0], 5)
    assert before['actual_path'][0, 0] == a['open'][pos+5]
    assert before['actual_path'][0, -1] == a['close'][pos+9]


def test_colour_uses_paired_sample_own_open_and_retains_flat_class():
    paths = np.array([[[100, 101, 102, 103, 104, 105, 99],
                       [80, 81, 82, 83, 84, 85, 90],
                       [120, 119, 119, 119, 120, 120, 120]]], dtype=float)
    p = colour(paths, np.array([1.]))
    assert np.allclose(p, [[1/3, 1/3, 1/3]])
    paths[0, 0, 0] = 98
    assert colour(paths, np.array([1.]))[0, 2] == .5


def test_joint_coverage_requires_every_close_and_energy_penalizes_wrong_trajectories():
    truth = np.zeros((2, 7)); samples = np.zeros((2, 10, 7))
    q = tube(samples); scores = path_scores(samples, q, truth)
    assert np.all(scores['energy'] == 0); assert np.all(scores['joint_coverage'] == 1)
    truth[0, 3] = 2
    scores = path_scores(samples, q, truth)
    assert scores['joint_coverage'][0] == 0 and scores['marginal_coverage'][0] == 5/6
    assert scores['energy'][0] == 2


def test_calibration_expands_entire_grid_using_calibration_paths_only():
    samples = np.zeros((10, 20, 7)); truth = np.zeros((10, 7)); truth[:, 5] = 1
    amount = calibrate_tube(samples, truth)
    q = tube(samples, amount)
    assert np.all(q[:, 0] <= truth[:, 1:]); assert np.all(q[:, 2] >= truth[:, 1:])
    x = np.ones((3, 65)); ex = expand(x)
    assert ex.shape == (21, 67)
    assert np.array_equal(ex[0, :65], x[0])
    assert ex[0, -1] == 1 and ex[1, -1] == 0
