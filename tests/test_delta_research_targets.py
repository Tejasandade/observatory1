import pytest
from decimal import Decimal

from gold_observatory.delta_research_targets import MINUTE, colour, five_minute_target


def minutes():
    return [dict(start_us=i*MINUTE, end_us=(i+1)*MINUTE,
                 open='100', high='100', low='100', close='100', volume='0') for i in range(5)]


def test_first_execution_defines_open_not_carried_minute():
    rows = minutes()
    rows[1].update(open='102', high='103', low='101', close='101', volume='10')
    for row in rows[2:]:
        row.update(open='101', high='101', low='101', close='101')
    actual = five_minute_target(rows)
    assert actual['open'] == Decimal('102') and actual['close'] == Decimal('101')
    assert actual['low'] == Decimal('101')  # the empty minute's 100 is not traded
    assert actual['high'] == Decimal('103') and actual['volume'] == 10
    assert actual['body_sign_label'] == actual['one_tick_label'] == 0


def test_multiple_traded_minutes_conserve_volume_and_ignore_empty_tail():
    rows = minutes()
    rows[0].update(open='100', high='102', low='99', close='101', volume='2')
    rows[2].update(open='103', high='105', low='102', close='104', volume='3')
    rows[-1].update(open='104', high='104', low='104', close='104')
    actual = five_minute_target(rows)
    assert (actual['open'], actual['high'], actual['low'], actual['close']) == (100, 105, 99, 104)
    assert actual['volume'] == 5 and actual['traded_minutes'] == 2


def test_empty_bar_is_flat_only_when_carried_prices_are_consistent():
    actual = five_minute_target(minutes())
    assert actual['body_sign_label'] == 1 and actual['traded_minutes'] == 0
    rows = minutes()
    rows[2].update(open='101', high='101', low='101', close='101')
    with pytest.raises(ValueError, match='inconsistent'):
        five_minute_target(rows)


@pytest.mark.parametrize('bad', [None, float('nan'), '-1'])
def test_missing_or_invalid_volume_cannot_become_empty(bad):
    rows = minutes(); rows[0]['volume'] = bad
    with pytest.raises(ValueError): five_minute_target(rows)


def test_gap_duplicate_and_misalignment_are_rejected():
    rows = minutes(); rows[3]['start_us'] += MINUTE
    with pytest.raises(ValueError): five_minute_target(rows)
    with pytest.raises(ValueError): five_minute_target(minutes()[:4])
    rows = minutes()
    for row in rows:
        row['start_us'] += MINUTE; row['end_us'] += MINUTE
    with pytest.raises(ValueError): five_minute_target(rows)


def test_decimal_boundary_and_literal_candle_colour_are_distinct():
    assert colour('4100.10', '4100.11') == 2
    assert colour('4100.10', '4100.11', '.01') == 1
    assert colour('4100.11', '4100.10', '.01') == 1
    assert colour('4100.10', '4100.12', '.01') == 2
    with pytest.raises(ValueError): colour('1', '2', '-.01')
