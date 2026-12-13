"""Bounded, drawing-independent chart observations using the client's MTL rules.

Latest stored candle revisions, not a historical point-in-time signal replay.
Origin ranges are an explicit OB proxy; no institutional intent is inferred.
"""
from types import SimpleNamespace

from .methodology import State, VERSION as MTL_VERSION
from .models import digest

VERSION = "chart-fvg-v1"
BAR_LIMIT = 600
ZONE_LIMIT = 120


def current_chart(events, instrument, frame, zone_limit=ZONE_LIMIT):
    events = [e for e in events if e.instrument == instrument
              and e.payload.timeframe == frame and e.payload.complete][-BAR_LIMIT:]
    bars = [SimpleNamespace(**e.payload.model_dump(), received_us=e.received_us)
            for e in events]
    bull, bear, previous, receipt, gaps = State(), State(), None, 0, 0
    candidates = []
    for bar in bars:
        if previous is not None and previous.end_us != bar.start_us:
            bull, bear, receipt = State(), State(), 0
            gaps += 1
        previous = bar
        receipt = max(receipt, bar.received_us, bar.end_us)
        for bullish, machine in ((True, bull), (False, bear)):
            found = machine.process(bar, bullish)
            if found:
                direction = "bullish" if bullish else "bearish"
                identity = {"version": VERSION, "instrument": instrument,
                            "timeframe": frame, "direction": direction, **found}
                candidates.append({**found, "id": digest(identity),
                                   "instrument": instrument, "timeframe": frame,
                                   "direction": direction,
                                   "midpoint": (found["lower"] + found["upper"]) / 2,
                                   "available_us": receipt})

    # Retain a bounded recent set, including filled/invalidated observations for
    # the optional history view. Never silently promote another timeframe.
    zones = candidates[-zone_limit:]
    for z in zones:
        bullish = z["direction"] == "bullish"
        gap_status, origin_status = "untouched", "untouched"
        touch = filled = origin_touch = invalidated = None
        expected, missing, known = z["confirmed_us"], False, z["available_us"]
        for c in bars:
            if c.start_us < z["confirmed_us"]:
                continue
            missing |= c.start_us != expected
            expected = c.end_us
            known = max(known, c.received_us, c.end_us)
            if touch is None and c.low <= z["upper"] and c.high >= z["lower"]:
                touch = c.end_us
                if filled is None:
                    gap_status = "partial"
            if filled is None and (c.low <= z["lower"] if bullish else c.high >= z["upper"]):
                filled, gap_status = c.end_us, "filled"
            if origin_touch is None and c.low <= z["origin_high"] and c.high >= z["origin_low"]:
                origin_touch = c.end_us
                if invalidated is None:
                    origin_status = "overlapped"
            if invalidated is None and (c.close < z["origin_low"] if bullish else c.close > z["origin_high"]):
                invalidated, origin_status = c.end_us, "invalidated"
        # A missing candle can hide a fill/invalidation. Preserve observed
        # terminal events, but never certify an open zone across missing data.
        if missing and filled is None:
            gap_status = "unknown_gap"
        if missing and invalidated is None:
            origin_status = "unknown_gap"
        z.update(gap_status=gap_status, gap_first_observed_touch_us=touch,
                 gap_filled_us=filled, origin_status=origin_status,
                 origin_first_observed_overlap_us=origin_touch,
                 origin_invalidated_us=invalidated, path_gap=missing,
                 status_available_us=known, origin_proxy_version="fvg-origin-v1")

    return {"version": VERSION, "detector_version": MTL_VERSION,
            "instrument": instrument, "timeframe": frame, "zones": zones,
            "bar_count": len(bars), "bar_limit": BAR_LIMIT, "zone_limit": zone_limit,
            "candidate_count": len(candidates),
            "truncated_count": max(0, len(candidates) - zone_limit),
            "gap_count": gaps, "start_us": bars[0].start_us if bars else None,
            "observed_through_us": bars[-1].end_us if bars else None,
            "available_us": max((max(b.received_us, b.end_us) for b in bars), default=None),
            "input_digest": digest([(e.identity(), e.received_us) for e in events]),
            "history_basis": "Latest stored revisions of retained complete chart bars; not a point-in-time backtest.",
            "message": "Client MTL state rules on this timeframe only. Filled means the far gap boundary was reached/crossed by observed price; no trade execution or predictive edge is implied. Missing intervals reset detection and make nonterminal zone status uncertain. Origin candle ranges are OB proxies."}
