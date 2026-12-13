from copy import deepcopy

import pytest

from scripts.study_strategy_transfer import decode


def test_decode_rejects_microsecond_archive_units_and_incomplete_intervals():
    case = {'duration_s': 14400}
    start = 1609459200000000
    raw = [[start // 1000, '100', '102', '98', '101', '5',
            (start + 14400_000_000) // 1000 - 1, '500', 5, '3', '300', 0]]
    result = decode(raw, case, start, start + 14400_000_000)
    assert result[0]['start_us'] == start and result[0]['end_us'] == start + 14400_000_000
    bad = deepcopy(raw); bad[0][0] *= 1000
    with pytest.raises(ValueError, match='Timestamp'): decode(bad, case, start, start + 14400_000_000)
    bad = deepcopy(raw); bad[0][6] += 1
    with pytest.raises(ValueError, match='Timestamp'): decode(bad, case, start, start + 14400_000_000)
    bad = deepcopy(raw); bad[0][9] = '10'
    with pytest.raises(ValueError, match='volume'): decode(bad, case, start, start + 14400_000_000)
    bad = deepcopy(raw); bad[0][6] -= 1000
    quarantine = []
    assert decode(bad, case, start, start + 14400_000_000, quarantine=quarantine) == []
    assert quarantine[0]['reason'].startswith('Provider returned shortened interval')
    bad = deepcopy(raw); bad[0][6] += 1
    with pytest.raises(ValueError, match='Timestamp'): decode(bad, case, start, start + 14400_000_000, quarantine=[])
