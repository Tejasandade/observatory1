"""Deterministic descriptive features. No model probabilities or trade signals."""
from __future__ import annotations

import math
from functools import lru_cache
from statistics import fmean

from .models import Candle, Event, digest

FEATURE_VERSION = "observations-v1"
DETECTOR_VERSION = "patterns-v1"
PARAMETERS = {"atr_window": 14, "context_window": 20, "expansion_atr": 1.5, "expansion_body": 0.7, "trend_efficiency": 0.4}


@lru_cache(maxsize=2048)
def candle_identity(event: Event):
    # Candle events and their payloads are frozen scalar models. Adjacent
    # feature windows reuse the same source candles; avoid serializing and
    # hashing those identical inputs up to 21 times. Revisions have distinct
    # cache keys. This cache is bounded and never includes mutable book lists.
    return event.identity()


def analyze(window: list[Event]) -> dict:
    """Analyze a closed bar using at most 20 preceding contiguous closed bars.

    References exclude the current bar. Missing intervals reset warmup; no
    synthetic candles, forward fills, future-confirmed pivots or hidden sessions.
    """
    event = window[-1]
    c: Candle = event.payload
    assert isinstance(c, Candle) and c.complete
    contiguous = [event]
    for previous in reversed(window[:-1]):
        if previous.payload.end_us != contiguous[0].payload.start_us:
            break
        contiguous.insert(0, previous)
        if len(contiguous) == 21:
            break
    prior = [e.payload for e in contiguous[:-1]]
    bars = prior + [c]
    span = c.high - c.low
    body = abs(c.close - c.open)
    atr = None
    if len(prior) >= 15:
        true_ranges = [max(b.high - b.low, abs(b.high - a.close), abs(b.low - a.close)) for a, b in zip(prior[:-1], prior[1:])]
        atr = fmean(true_ranges[-14:])
    ready = len(prior) >= 20
    previous_high = max(b.high for b in prior) if ready else None
    previous_low = min(b.low for b in prior) if ready else None
    relative_volume = weighted_price = realized = momentum = efficiency = None
    if ready:
        returns = [math.log(b.close / a.close) for a, b in zip(bars[:-1], bars[1:])]
        realized = math.sqrt(sum(r * r for r in returns)) * 10000
        momentum = math.log(c.close / prior[0].close) * 10000
        distance = sum(abs(b.close - a.close) for a, b in zip(bars[:-1], bars[1:]))
        efficiency = abs(c.close - prior[0].close) / distance if distance else 0.0
        if all(b.volume is not None for b in bars):
            baseline = fmean(b.volume for b in prior)
            relative_volume = c.volume / baseline if baseline > 0 else None
            # Quote counts must never become a traded-volume weighted proxy.
            if c.volume_unit == 'contracts':
                total = sum(b.volume for b in bars[-20:])
                weighted_price = sum((b.high + b.low + b.close) / 3 * b.volume for b in bars[-20:]) / total if total > 0 else None
    ratio = span / atr if atr and atr > 0 else None
    observations = {
        "range": span, "body": body, "body_ratio": body / span if span else None,
        "upper_wick": c.high - max(c.open, c.close), "lower_wick": min(c.open, c.close) - c.low,
        "close_location": (c.close - c.low) / span if span else None,
        "prior_atr14": atr, "range_to_prior_atr": ratio,
        "return_bps": math.log(c.close / prior[-1].close) * 10000 if prior else None,
        "realized_vol20_bps": realized, "momentum20_bps": momentum, "efficiency20": efficiency,
        "prior_high20": previous_high, "prior_low20": previous_low,
        "volume": c.volume, "volume_unit": c.volume_unit, "relative_volume20": relative_volume,
        "rolling20_bar_weighted_price_proxy": weighted_price,
    }
    patterns = []
    if ready:
        if c.high > previous_high and c.close < previous_high:
            patterns.append("upper_range_rejection")
        if c.low < previous_low and c.close > previous_low:
            patterns.append("lower_range_rejection")
        if c.close > previous_high:
            patterns.append("close_above_prior_range")
        if c.close < previous_low:
            patterns.append("close_below_prior_range")
        if ratio is not None and ratio >= 1.5 and observations["body_ratio"] is not None and observations["body_ratio"] >= 0.7:
            patterns.append("upward_expansion" if c.close > c.open else "downward_expansion")
    state = "warming_up"
    if ready:
        state = "directional_up" if efficiency >= 0.4 and momentum > 0 else "directional_down" if efficiency >= 0.4 and momentum < 0 else "low_directional_efficiency"
    source_ids = [candle_identity(e) for e in contiguous]
    result = {
        "instrument": event.instrument, "timeframe": c.timeframe, "bar_start_us": c.start_us,
        "event_us": c.end_us, "available_us": max(e.received_us for e in contiguous),
        "feature_version": FEATURE_VERSION, "detector_version": DETECTOR_VERSION,
        "parameters": PARAMETERS, "input_event_ids": source_ids,
        "historical_input": any(e.historical for e in contiguous),
        "quality": {"contiguous_prior_bars": len(prior), "required_prior_bars": 20, "ready": ready},
        "observation": observations,
        "interpretation": {"state": state, "patterns": patterns, "validated": False},
        "prediction": {"status": "not_validated", "message": "No predictive model has been validated. Edge is unknown."},
    }
    result["id"] = digest(result)
    return result


class MarketEngine:
    """Bounded projections, driven only by market events, never client levels."""
    def __init__(self):
        self.series: dict[tuple[str, str], list[Event]] = {}
        self.features: dict[tuple[str, str], list[dict]] = {}
        self.latest: dict[tuple[str, str], Event] = {}
        self.trades: dict[str, list[Event]] = {}
        self.series_versions: dict[tuple[str, str], int] = {}

    def apply(self, event: Event) -> list[dict]:
        p = event.payload
        if not isinstance(p, Candle):
            key = (event.instrument, p.kind)
            if key not in self.latest or event.event_us >= self.latest[key].event_us:
                self.latest[key] = event
            if p.kind == "trade":
                tape = self.trades.setdefault(event.instrument, [])
                tape.append(event)
                tape.sort(key=lambda e: (e.event_us, e.received_us))
                del tape[:-80]
            return []
        if not p.complete:
            return []
        key = (event.instrument, p.timeframe)
        rows = self.series.setdefault(key, [])
        outputs = self.features.setdefault(key, [])
        index = next((i for i, e in enumerate(rows) if e.payload.start_us >= p.start_us), len(rows))
        if index < len(rows) and rows[index].payload.start_us == p.start_us:
            if rows[index].identity() == event.identity() or rows[index].received_us > event.received_us:
                return []
            rows[index] = event
        else:
            # Old backfills outside the bounded live projection stay in journal.
            if len(rows) >= 600 and index == 0:
                return []
            rows.insert(index, event)
            outputs.insert(index, {})
        changed = []
        self.series_versions[key] = self.series_versions.get(key, 0) + 1
        for i in range(index, min(len(rows), index + 21)):
            feature = analyze(rows[max(0, i - 20): i + 1])
            if outputs[i].get("id") != feature["id"]:
                outputs[i] = feature
                changed.append(feature)
        if len(rows) > 600:
            del rows[:-600]
            del outputs[:-600]
        return changed

    def fingerprint(self) -> str:
        return digest({f"{i}/{t}": [f["id"] for f in fs] for (i, t), fs in sorted(self.features.items())})
