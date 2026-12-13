"""Bounded, causal forecasting experiments. Forecasts never authorize orders.

The first model is an empirical analogue baseline. Each selected historical
origin contributes an intact OHLC path, scaled by volatility known at that origin.
Its empirical frequencies and marginal intervals are NOT calibrated probabilities
or a claim of executable profitability. More expensive models must beat this
baseline in a separately versioned experiment before deployment.
"""
from __future__ import annotations

import asyncio
import copy
import gzip
import json
import logging
import math
import statistics
import time

from .models import FRAMES, Candle, canonical, digest, now_us
from .storage_health import unpack_raw

log = logging.getLogger(__name__)
VERSION = "multiscale-ohlc-v2"
PARAMETERS = {"context_bars": 20, "horizon": 6, "neighbours": 48,
              "minimum_neighbours": 24, "maximum_bars": 600,
              "scored_steps": [2, 3, 6], "interval": [0.1, 0.9]}
MARKETS = ("delta:PAXGUSD", "delta:BTCUSD")
MODELS = [
    {"id": VERSION, "name": "Candlex multiscale paths", "status": "experimental",
     "license": "project implementation", "role": "Per-asset and interval context selection on earlier candles; not an established directional edge"},
    {"id": "live-bridge-multiscale-v2", "name": "Candlex live scenario conditioning", "status": "prospective_testing",
     "license": "project implementation", "role": "Price-conditioned estimates; Gaussian bridge assumption; independent half-bar forward checkpoints; unvalidated"},
    {'id':'paxg-study-v2','name':'PAXG chronological research','status':'shadow_only',
     'license':'project implementation','role':'Regularized classifiers and boosted trees; separate calibration and test periods. Numeric inference only; no order permission.'},
    {"id": "timesfm-2.5", "name": "Google TimesFM 2.5", "status": "benchmark_only",
     "license": "Apache-2.0", "role": "Offline adapter prepared; no real checkpoint run or live integration yet",
     "source": "https://huggingface.co/google/timesfm-2.5-200m-pytorch"},
    {"id": "chronos-2", "name": "Amazon Chronos-2", "status": "research_candidate",
     "license": "Apache-2.0", "role": "Candidate for a future controlled comparison",
     "source": "https://huggingface.co/amazon/chronos-2"},
    {"id": "timesfm-3", "name": "Google TimesFM 3", "status": "production_excluded",
     "license": "timesfm-non-commercial-license-v1.0 (pretrained weights)",
     "role": "Default weights excluded from this client deployment",
     "source": "https://github.com/google-research/timesfm"},
]


def quantile(values, q):
    values = sorted(values)
    x = (len(values) - 1) * q
    a = int(x)
    return values[a] + (values[min(a + 1, len(values) - 1)] - values[a]) * (x - a)


def direction(change, deadband):
    return "up" if change > deadband else "down" if change < -deadband else "flat"


def frequencies(changes, deadband):
    counts = {k: 0 for k in ("up", "flat", "down")}
    for value in changes:
        counts[direction(value, deadband)] += 1
    return {k: v / len(changes) for k, v in counts.items()}


def wilson(p, n):
    z = 1.96
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [max(0, centre - half), min(1, centre + half)]


def clean_bars(rows, cutoff):
    """Only inputs actually available by issue time; never fill missing bars."""
    latest = {}
    for row in rows:
        if (row.get("complete") and row["end_us"] <= cutoff and row.get("received_us", 0) <= cutoff
                and all(math.isfinite(row[k]) and row[k] > 0 for k in ("open", "high", "low", "close"))
                and row["low"] <= min(row["open"], row["close"]) <= max(row["open"], row["close"]) <= row["high"]):
            if row["start_us"] not in latest or row.get("received_us", 0) >= latest[row["start_us"]].get("received_us", 0):
                latest[row["start_us"]] = row
    return sorted(latest.values(), key=lambda b: b["start_us"])[-PARAMETERS["maximum_bars"]:]


def states(bars):
    result = {}
    for i in range(PARAMETERS["context_bars"], len(bars)):
        window = bars[i - 20:i + 1]
        if any(a["end_us"] != b["start_us"] for a, b in zip(window, window[1:])):
            continue
        ranges = [max(b["high"] - b["low"], abs(b["high"] - a["close"]), abs(b["low"] - a["close"]))
                  for a, b in zip(window, window[1:])]
        scale = max(statistics.fmean(ranges), window[-1]["close"] * 1e-8)
        c = bars[i]
        span = max(c["high"] - c["low"], scale * .01)
        result[i] = (scale, ((c["close"] - bars[i - 5]["close"]) / (scale * 5),
                            (c["close"] - bars[i - 20]["close"]) / (scale * 20),
                            (c["close"] - c["open"]) / scale,
                            (c["close"] - c["low"]) / span - .5))
    return result


def projection(bars, features, origin, tick):
    horizon = PARAMETERS["horizon"]
    if origin not in features:
        return None
    scale, state = features[origin]
    candidates = []
    for i in features:
        if i + horizon > origin:
            continue
        if any(bars[j]["end_us"] != bars[j + 1]["start_us"] for j in range(i, i + horizon)):
            continue
        distance = sum((a - b) ** 2 for a, b in zip(state, features[i][1]))
        candidates.append((distance, i))
    selected = []
    for _, i in sorted(candidates):
        # Separate outcome windows. Contexts/regimes can still be dependent;
        # the sample count is never labelled an independent observation count.
        if all(abs(i - j) >= horizon for j in selected):
            selected.append(i)
        if len(selected) >= PARAMETERS["neighbours"]:
            break
    if len(selected) < PARAMETERS["minimum_neighbours"]:
        return None
    reference = bars[origin]["close"]
    points = []
    for step in range(1, horizon + 1):
        samples = {k: [max(reference * 1e-6, reference + scale *
                      (bars[i + step][k] - bars[i]["close"]) / features[i][0]) for i in selected]
                   for k in ("open", "high", "low", "close")}
        median = {k: quantile(v, .5) for k, v in samples.items()}
        median["high"] = max(median.values())
        median["low"] = min(median.values())
        changes = [p - reference for p in samples["close"]]
        probs = frequencies(changes, tick)
        candle = frequencies([c - o for c, o in zip(samples["close"], samples["open"])], tick)
        # Unconditional volatility-scaled analogue pool is an explicit baseline.
        baseline = frequencies([scale * (bars[i + step]["close"] - bars[i]["close"]) / features[i][0]
                                for _, i in candidates], tick)
        baseline_candle = frequencies([scale * (bars[i + step]["close"] - bars[i + step]["open"]) / features[i][0]
                                       for _, i in candidates], tick)
        points.append({"step": step, **median,
                       "lower": quantile(samples["close"], .1), "upper": quantile(samples["close"], .9),
                       'inner_lower': quantile(samples['close'],.25), 'inner_upper': quantile(samples['close'],.75),
                       "probabilities": probs, "candle_probabilities": candle,
                       "up_binomial_reference_interval95": wilson(probs["up"], len(selected)),
                       "baseline_probabilities": baseline, "baseline_candle_probabilities": baseline_candle})
    from .forecast_paths import representatives
    paths = [[{k: max(reference*1e-6, reference+scale*(bars[i+h][k]-bars[i]['close'])/features[i][0])
               for k in ('open','high','low','close')} for h in range(1,horizon+1)] for i in selected]
    duration = bars[origin]['end_us'] - bars[origin]['start_us']
    scenarios = representatives(paths, [1/len(paths)]*len(paths), reference, max(tick,scale*.25), bars[origin]['end_us'], duration)
    return {"points": points, 'scenarios': scenarios, "sample_count": len(selected), "candidate_count": len(candidates),
            "selected_origins_us": [bars[i]["end_us"] for i in selected], "scale": scale}


def forecast(rows, instrument, frame, issued_us, tick):
    if instrument not in MARKETS or frame not in FRAMES:
        return {"status": "unsupported", "message": "Forecast research currently supports native Delta PAXG and BTC intervals."}
    if not tick or not math.isfinite(tick) or tick <= 0:
        return {"status": "blocked", "message": "A verified venue tick size is required."}
    bars = clean_bars(rows, issued_us)
    if not bars:
        return {"status": "warming_up", "message": "Waiting for complete, available candles."}
    duration = FRAMES[frame] * 1_000_000
    last = bars[-1]
    if not 0 <= issued_us - last["end_us"] < duration:
        return {"status": "stale", "message": "Latest completed candle is too old for a new forecast."}
    features = states(bars)
    from .multiscale_forecast import project
    projected = project(bars, features, len(bars) - 1, tick)
    if not projected:
        return {"status": "warming_up", "message": "Need at least 24 separated six-bar examples with contiguous context and outcomes.",
                "available_bars": len(bars)}
    for point in projected["points"]:
        point["start_us"] = last["end_us"] + (point["step"] - 1) * duration
        point["end_us"] = point["start_us"] + duration
        point["unopened_at_issue"] = point["start_us"] >= issued_us
    body = {"model_version": VERSION, "parameters": PARAMETERS, "instrument": instrument, "timeframe": frame,
            "status": "experimental", "issued_us": issued_us, "origin_end_us": last["end_us"],
            "reference_close": last["close"], "tick_size": tick,
            "valid_until_us": last["end_us"] + 6 * duration, "price_basis": last["price_basis"],
            "first_unopened_step": next(p["step"] for p in projected["points"] if p["unopened_at_issue"]),
            "input_hash": digest(bars), "input_count": len(bars),
            "input_first_us": bars[0]["start_us"], "input_last_received_us": max(b.get("received_us", 0) for b in bars),
            "input_tail_event_ids": [b.get("event_id") for b in bars[-21:]],
            "input_event_ids_hash": digest([b.get("event_id") for b in bars]),
            "validation_status": "experimental_not_calibrated", "execution_eligible": False,
            "frequency_interval_assumption": "Binomial independence approximation only; market contexts may remain dependent.",
            "basis": "Earlier-data selection of multiscale-conditioned intact paths. Candle colour uses literal close versus open; direction uses the reference close. Bands are marginal 10–90% close quantiles, not a simultaneous path guarantee. Context selection is not independent validation.",
            **projected}
    body["id"] = digest([VERSION, instrument, frame, last["end_us"]])
    return body


def scores(run, bars):
    """Score frozen forecasts against later recorded closes; no fill assumptions."""
    by_end = {b["end_us"]: b for b in bars}
    rows = []
    for p in run["points"]:
        if p["step"] not in run.get('scored_steps', PARAMETERS["scored_steps"]) or not p["unopened_at_issue"]:
            continue
        b = by_end.get(p["end_us"])
        if not b:
            return {"status": "unknown_gap", "scores": [], "message": "Required future candle is missing; outcome not invented."}
        actual = direction(b["close"] - run["reference_close"], p.get('direction_deadband',run["tick_size"]))
        candle_actual = direction(b["close"] - b["open"], p.get('candle_deadband',run.get('candle_deadband',run["tick_size"])))
        brier = lambda probs: sum((probs[k] - int(k == actual)) ** 2 for k in ("up", "flat", "down"))
        rows.append({"step": p["step"], "actual": actual, "close": b["close"],
                     "event_id": b.get("event_id"), "received_us": b.get("received_us"),
                     "brier": brier(p["probabilities"]), "baseline_brier": brier(p["baseline_probabilities"]),
                     "candle_actual": candle_actual,
                     "up_probability": p["probabilities"]["up"], "green_probability": p["candle_probabilities"]["up"],
                     "candle_brier": sum((p["candle_probabilities"][k] - int(k == candle_actual)) ** 2 for k in ("up", "flat", "down")),
                     "baseline_candle_brier": sum((p["baseline_candle_probabilities"][k] - int(k == candle_actual)) ** 2 for k in ("up", "flat", "down")),
                     "candle_correct": max(p['candle_probabilities'],key=p['candle_probabilities'].get)==candle_actual,
                     "baseline_candle_correct": max(p['baseline_candle_probabilities'],key=p['baseline_candle_probabilities'].get)==candle_actual,
                     "absolute_error": abs(p["close"] - b["close"]),
                     "naive_absolute_error": abs(run["reference_close"] - b["close"]),
                     "inside_interval": p["lower"] <= b["close"] <= p["upper"]})
    return {"status": "resolved", "scores": rows}


def walk_forward(rows, tick, maximum_tests=36):
    """Fixed-model chronological diagnostic on final stored revisions, not live P&L."""
    features = states(rows)
    outcomes = []
    # Fixed origins are selected without inspecting results. Labels of every
    # training neighbour end at or before the simulated decision origin.
    origins = list(range(210, len(rows) - 6, 6))[-maximum_tests:]
    for origin in origins:
        p = projection(rows, features, origin, tick)
        if not p:
            continue
        run = {**p, "reference_close": rows[origin]["close"], "tick_size": tick}
        duration = rows[origin]["end_us"] - rows[origin]["start_us"]
        for point in run["points"]:
            point.update(end_us=rows[origin]["end_us"] + point["step"] * duration,
                         unopened_at_issue=point["step"] >= 2)
        value = scores(run, rows[origin + 1:origin + 7])
        if value["status"] == "resolved":
            outcomes.append(value)
    return {"mode": "historical_reconstruction", "origins": len(outcomes),
            "metrics": summarize(outcomes), "promoted": False,
            "note": "Fixed chronological diagnostic using final stored revisions. Overlapping contexts and market regimes remain dependent. No model selection, untouched holdout or profit claim."}


def summarize(outcomes):
    rows = [s for o in outcomes if o["status"] == "resolved" for s in o["scores"]]
    if not rows:
        return {"scored_targets": 0}
    mean = lambda name: statistics.fmean(r[name] for r in rows)
    baseline = mean("baseline_brier")
    calibration = []
    for lower in (0, .2, .4, .6, .8):
        bucket = [r for r in rows if min(4, int(r["up_probability"] * 5)) == round(lower * 5)]
        if bucket:
            calibration.append({"lower": lower, "upper": lower + .2, "count": len(bucket),
                                "mean_probability": statistics.fmean(r["up_probability"] for r in bucket),
                                "observed_up_frequency": statistics.fmean(r["actual"] == "up" for r in bucket)})
    accuracy = ({'candle_accuracy':mean('candle_correct'),'baseline_candle_accuracy':mean('baseline_candle_correct')}
                if all('candle_correct' in r and 'baseline_candle_correct' in r for r in rows) else {})
    return {"scored_targets": len(rows), **accuracy, "brier": mean("brier"), "baseline_brier": baseline,
            "brier_skill": 1 - mean("brier") / baseline if baseline else None,
            "candle_brier": mean("candle_brier"), "baseline_candle_brier": mean("baseline_candle_brier"),
            "mae": mean("absolute_error"), "naive_mae": mean("naive_absolute_error"),
            "interval_coverage": mean("inside_interval"), "nominal_interval_coverage": .8,
            "calibration_bins": calibration,
            "by_step": [{"step": step, "count": len(group),
                         "brier": statistics.fmean(r["brier"] for r in group),
                         "candle_brier": statistics.fmean(r["candle_brier"] for r in group),
                         "baseline_brier": statistics.fmean(r["baseline_brier"] for r in group)}
                        for step in sorted({r['step'] for r in rows}) if (group := [r for r in rows if r["step"] == step])]}


class ForecastJournal:
    def __init__(self, store):
        self.db = store.db
        self._pending_cursor = {}
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS forecast_runs(
                seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, model_version TEXT NOT NULL,
                instrument TEXT NOT NULL, timeframe TEXT NOT NULL, origin_end_us INTEGER NOT NULL,
                issued_us INTEGER NOT NULL, body BLOB NOT NULL,
                UNIQUE(model_version,instrument,timeframe,origin_end_us));
            CREATE INDEX IF NOT EXISTS forecast_market ON forecast_runs(instrument,timeframe,seq DESC);
            CREATE TABLE IF NOT EXISTS forecast_outcomes(
                seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL REFERENCES forecast_runs(id),
                scored_us INTEGER NOT NULL, status TEXT NOT NULL, body BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS forecast_targets(
                seq INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES forecast_runs(id),
                step INTEGER NOT NULL, scored_us INTEGER NOT NULL, status TEXT NOT NULL,
                body BLOB NOT NULL, UNIQUE(run_id,step));
        """)

    def save(self, run):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO forecast_runs(id,model_version,instrument,timeframe,origin_end_us,issued_us,body) VALUES(?,?,?,?,?,?,?)",
                            (run["id"], run['model_version'], run["instrument"], run["timeframe"], run["origin_end_us"],
                             run["issued_us"], gzip.compress(canonical(run).encode(), compresslevel=3)))
        return self.get(run["id"])

    def get(self, identifier):
        row = self.db.execute("SELECT body FROM forecast_runs WHERE id=?", (identifier,)).fetchone()
        return json.loads(unpack_raw(row[0])) if row else None

    def history(self, instrument, frame, limit=30):
        rows = self.db.execute("SELECT r.body,o.body FROM forecast_runs r LEFT JOIN forecast_outcomes o ON r.id=o.id WHERE r.instrument=? AND r.timeframe=? ORDER BY r.seq DESC LIMIT ?",
                               (instrument, frame, limit))
        return [{"forecast": json.loads(unpack_raw(r[0])), "outcome": json.loads(unpack_raw(r[1])) if r[1] else None} for r in rows]

    def pending(self, instrument, frame):
        # LIMIT after the anti-join scanned the entire resolved history when
        # few issues remained pending. Bound indexed issue IDs FIRST. Revisit
        # older pages incrementally so an old unresolved issue is not lost.
        key=(instrument,frame)
        recent=self.db.execute('''SELECT seq,id FROM forecast_runs
            WHERE instrument=? AND timeframe=? ORDER BY seq DESC LIMIT 256''',key).fetchall()
        if not recent:return []
        before=min(self._pending_cursor.get(key,recent[-1][0]),recent[-1][0])
        older=self.db.execute('''SELECT seq,id FROM forecast_runs
            WHERE instrument=? AND timeframe=? AND seq<? ORDER BY seq DESC LIMIT 32''',(*key,before)).fetchall()
        if older:self._pending_cursor[key]=older[-1][0]
        else:self._pending_cursor.pop(key,None)
        result=[]
        for group,limit in ((recent,120),(older,32)):
            if not group:continue
            ids=[r[1] for r in group]
            rows=self.db.execute(f'''SELECT r.body FROM forecast_runs r
                WHERE r.id IN ({','.join('?' for _ in ids)})
                AND NOT EXISTS(SELECT 1 FROM forecast_outcomes o WHERE o.id=r.id)
                ORDER BY r.seq DESC LIMIT ?''',(*ids,limit))
            result.extend(json.loads(unpack_raw(r[0])) for r in rows)
        return result

    def target_steps(self, identifier):
        return {r[0] for r in self.db.execute('SELECT step FROM forecast_targets WHERE run_id=?',(identifier,))}

    def resolve_target(self, run, point, bars, now, observation_mode):
        result=scores({**run,'points':[point]},bars)
        result.update(run_id=run['id'],step=point['step'],model_version=run['model_version'],
                      scored_us=now,observation_mode=observation_mode)
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO forecast_targets(run_id,step,scored_us,status,body) VALUES(?,?,?,?,?)',
                (run['id'],point['step'],now,result['status'],gzip.compress(canonical(result).encode(),compresslevel=3)))

    def target_summary(self,instrument,frame):
        # This is explicitly a RECENT-ISSUE summary. The full immutable record
        # remains available separately; a dashboard poll never sorts it all.
        rows=self.db.execute('''WITH recent AS MATERIALIZED (
            SELECT id FROM forecast_runs WHERE instrument=? AND timeframe=? ORDER BY seq DESC LIMIT 400)
            SELECT t.body FROM recent r JOIN forecast_targets t ON t.run_id=r.id
            ORDER BY t.seq DESC LIMIT 400''',(instrument,frame))
        values=[json.loads(unpack_raw(r[0])) for r in rows]
        eligible=[o for o in values if o['observation_mode']=='later_recorded_closed_candles']
        by_model={}
        for version in sorted({o['model_version'] for o in eligible}):
            model=[o for o in eligible if o['model_version']==version]
            by_model[version]={str(step):summarize([o for o in model if o['step']==step]) for step in sorted({o['step'] for o in model})}
        return {'by_model':by_model,'recent_target_records':len(values),
                'restart_reconstructions_excluded':len(values)-len(eligible),
                'unknown_targets':sum(o['status']!='resolved' for o in eligible),
                'recent_issue_limit':400,
                'basis':'Up to 400 targets from the latest 400 issued forecasts; forward observations only. Full history is retained. Successive origins overlap. Scores are not trade returns.'}

    def resolve(self, run, outcome, now):
        body = {**outcome, "id": run["id"], "scored_us": now, "model_version": run["model_version"]}
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO forecast_outcomes(id,scored_us,status,body) VALUES(?,?,?,?)",
                            (run["id"], now, body["status"], gzip.compress(canonical(body).encode(), compresslevel=3)))


class ForecastEngine:
    """Small periodic worker; expensive calculations leave the capture event loop."""
    def __init__(self, store, clock=now_us):
        self.journal = ForecastJournal(store)
        self.clock = clock
        self.started_us = clock()
        self.cache = {}
        self.seen = {}
        self.errors = {}
        self.next_resolution = {}
        self.live_context = {}
        self.diagnostics = {}
        self.diagnostic_due = {}
        self.retry_at = {}
        self.sampled = {}
        self.target_quality = {}
        from .research_models import ResearchModels
        self.research = ResearchModels()
        from .minute_forecast import MinuteForecast
        self.minute_model = MinuteForecast(store,self.started_us)
        from .conditional_price import PriceRanges
        self.price_ranges = PriceRanges(store,self.started_us)
        from .flow_forecast import FlowResearch
        self.flow_model = FlowResearch(store,self.started_us,clock=self.clock)
        from .trajectory_forecast import TrajectoryModels
        self.joint_model = TrajectoryModels()
        self.joint_seen = {}
        from .forecast_intervals import IntervalForecasts
        self.intervals = IntervalForecasts(self)
        self.research_refresh_at = 0

    @staticmethod
    def bars(events):
        return [{**e.payload.model_dump(), "received_us": e.received_us, "event_id": e.identity()}
                for e in events[-600:] if isinstance(e.payload, Candle)]

    async def update(self, instrument, frame, rows, tick):
        now = self.clock()
        key = (instrument, frame)
        source_seq = self.journal.db.execute('SELECT MAX(seq) FROM events').fetchone()[0] or 0
        # Resolve even when current input is stale. Missing future intervals
        # remain unknown; reconnects do not manufacture a tick execution path.
        pending = self.journal.pending(instrument, frame)
        remaining = []
        clean=clean_bars(rows,now)
        quality_changed=False
        for run in pending:
            done=self.journal.target_steps(run['id'])
            observation_mode='after_restart_reconstruction' if run['issued_us']<self.started_us else 'later_recorded_closed_candles'
            for point in run['points']:
                if point['step'] not in run.get('scored_steps',PARAMETERS['scored_steps']) or not point['unopened_at_issue'] or point['step'] in done:
                    continue
                due=point['end_us']+30_000_000
                if now>=due:
                    self.journal.resolve_target(run,point,clean,now,observation_mode);quality_changed=True
                else:remaining.append(due)
            outcome_end = run.get('forecast_horizon_end_us',run['valid_until_us'])
            if now < outcome_end + 30_000_000:
                remaining.append(outcome_end + 30_000_000)
                continue
            outcome = scores(run, clean)
            outcome["observation_mode"] = "after_restart_reconstruction" if run["issued_us"] < self.started_us else "later_recorded_closed_candles"
            self.journal.resolve(run, outcome, now)
        self.next_resolution[key] = min(remaining, default=float('inf'))
        if quality_changed or key not in self.target_quality:
            self.target_quality[key]=self.journal.target_summary(instrument,frame)
        if not rows:
            return
        identity = (rows[-1].get("event_id") or digest(rows[-1]), tick, len(rows), rows[0].get('event_id'))
        if self.seen.get(key) == identity:
            return
        result = await asyncio.to_thread(forecast, rows, instrument, frame, now, tick)
        if result.get("id"):
            from .live_forecast import prepare
            result['source_journal_max_seq'] = source_seq
            self.live_context[key] = await asyncio.to_thread(prepare, rows, result, now)
            # Same origin is frozen even if its candle is subsequently revised.
            calculated_hash = result['input_hash']
            result = self.journal.save(result)
            if result['input_hash'] != calculated_hash:
                self.live_context.pop(key, None)
            self.next_resolution[key] = min(self.next_resolution[key], result['valid_until_us'] + 30_000_000)
            self.track_targets(key,result)
            result['diagnostic'] = {'mode':'rolling_context_selection',
                'selection':result.get('context_selection'), 'promoted':False,
                'note':'Earlier-data selection only; live target scores remain separate.'}
        else:
            self.live_context.pop(key, None)
        self.cache[key] = result
        try:
            candidate = await asyncio.to_thread(self.research.predict, rows, instrument, frame, now, tick)
        except Exception:
            candidate = None
            self.research.error = 'Research inference failed; live capture and original forecasts continue.'
            log.exception('Shadow research inference failed for %s %s',instrument,frame)
        if candidate:
            candidate['source_journal_max_seq'] = source_seq
            saved = self.journal.save(candidate)
            if saved['input_hash'] != candidate['input_hash']:
                self.research.paths.pop(key, None)
            self.research.cache[key] = saved
            self.next_resolution[key] = min(self.next_resolution[key], saved['valid_until_us'] + 30_000_000)
            self.track_targets(key,saved)
        else:
            self.research.cache.pop(key, None)
        self.seen[key] = identity
        self.errors.pop(key, None)

    def track_targets(self,key,run):
        done=self.journal.target_steps(run['id'])
        due=[p['end_us']+30_000_000 for p in run['points'] if p['unopened_at_issue'] and p['step'] in run.get('scored_steps',PARAMETERS['scored_steps']) and p['step'] not in done]
        if due:self.next_resolution[key]=min(self.next_resolution.get(key,float('inf')),min(due))

    def forward_quality(self,instrument,frame):
        return copy.deepcopy(self.target_quality.get((instrument,frame),{'by_model':{},'recent_target_records':0,'basis':'Waiting for the first completed forward target.'}))

    async def update_joint(self,instrument,rows,tick):
        """Minute-checkpoint inference only; no fitting or history scans here."""
        now=self.clock();bundle=self.joint_model.bundles.get(instrument)
        if not bundle or not rows:return
        key=(bundle['id'],rows[-1].get('event_id'),rows[-1]['end_us'],tick,now//300_000_000)
        if self.joint_seen.get(instrument)==key:return
        self.joint_seen[instrument]=key
        try:
            value=await asyncio.to_thread(self.joint_model.calculate,instrument,rows,now,tick)
            if value:
                value=self.journal.save(value)
                self.joint_model.cache[instrument]=value
                self.joint_model.errors.pop(instrument,None)
                self.track_targets((instrument,'5m'),value)
            else:self.joint_model.cache.pop(instrument,None)
        except Exception:
            self.joint_model.cache.pop(instrument,None)
            log.exception('Joint forecast unavailable; live capture continues')

    async def run(self, runtime):
        await asyncio.sleep(5)
        from .forecast_intervals import DEFAULT_COMPARE
        for instrument in MARKETS:
            for frame in DEFAULT_COMPARE:self.intervals.touch(instrument,frame)
        while True:
            if not runtime.offline and not runtime.fatal and not runtime.clock_block():
                if time.monotonic() >= self.research_refresh_at:
                    await asyncio.to_thread(self.research.refresh)
                    await asyncio.to_thread(self.minute_model.refresh)
                    await asyncio.to_thread(self.price_ranges.refresh)
                    await asyncio.to_thread(self.flow_model.refresh)
                    await asyncio.to_thread(self.joint_model.refresh)
                    self.research_refresh_at = time.monotonic() + 60
                for instrument in MARKETS:
                    for frame in FRAMES:
                        try:
                            key = (instrument, frame)
                            if time.monotonic() < self.retry_at.get(key, 0):
                                continue
                            # A single prospective half-bar checkpoint is saved,
                            # not every browser poll or every changing quote.
                            live = runtime.live_chart.snapshot(runtime.engine, instrument, frame, self.clock())
                            self.checkpoint(instrument, frame, live)
                            events = list(runtime.engine.series.get((instrument, frame), []))
                            if events:
                                tick = float(runtime.products.get(instrument, {}).get("tick_size") or 0)
                                if frame=='1m':
                                    await self.update_joint(instrument,self.bars(events),tick)
                                if instrument=='delta:PAXGUSD' and frame=='1m':
                                    try:
                                        self.price_ranges.update(self.bars(events),self.clock(),tick)
                                    except Exception:
                                        self.price_ranges.current=None
                                        log.exception('Conditional price range failed; capture and colour forecasts continue')
                                    try:
                                        self.minute_model.update(self.bars(events),self.clock(),tick)
                                    except Exception:
                                        self.minute_model.current=None
                                        log.exception('Minute research failed; existing capture and forecasts continue')
                                    try:
                                        await self.flow_model.update(self.bars(events),self.clock(),tick,
                                            copy.deepcopy(self.minute_model.current),runtime.db_path)
                                    except Exception:
                                        self.flow_model.current=None
                                        log.exception('Flow challenger failed; the price model and capture continue')
                                identity = (events[-1].identity(), tick, len(events), events[0].identity())
                                if self.seen.get((instrument, frame)) == identity and self.clock() < self.next_resolution.get((instrument, frame), 0):
                                    continue
                                await self.update(instrument, frame, self.bars(events), tick)
                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            self.retry_at[(instrument, frame)] = time.monotonic() + 15
                            self.errors[(instrument, frame)] = "Forecast worker unavailable; live capture continues."
                            log.exception("Forecast experiment failed for %s %s", instrument, frame)
                        await asyncio.sleep(.05)
                # Derived chart intervals are requested on demand. Disk reads
                # and fitting leave the event loop; native capture stays first.
                await self.intervals.run_once(runtime)
            await asyncio.sleep(5)

    def nowcast(self, instrument, frame, live, level=None, invalidation=None, last_step=6):
        from .live_forecast import estimate
        if frame.endswith('M'):
            return {'status':'unavailable','message':'Calendar intervals use completed-candle forecasts; intrabar conditioning is unavailable.',
                    'server_us':self.clock(),'execution_eligible':False}
        context = self.live_context.get((instrument, frame)) if frame in FRAMES else self.intervals.contexts.get((instrument,frame))
        return estimate(context, live, self.clock(), level, invalidation, last_step)

    def checkpoint(self, instrument, frame, live):
        """Freeze one half-bar live estimate for prospective comparison."""
        key = (instrument, frame)
        context = self.live_context.get(key)
        if not context or self.sampled.get(key) == context['origin_end_us']:
            return
        now = self.clock()
        fraction = (now - context['origin_end_us']) / context['duration_us']
        if not .5 <= fraction < .65:
            return
        value = self.nowcast(instrument, frame, live)
        if value.get('status') != 'experimental':
            return
        value['checkpoint'] = 'first_fresh_observation_between_50_and_65_percent'
        self.journal.save(value)
        self.sampled[key] = context['origin_end_us']
        self.next_resolution[key] = min(self.next_resolution.get(key, float('inf')), value['valid_until_us'] + 30_000_000)
        self.track_targets(key,value)

    def snapshot(self, instrument, frame):
        from .timeframes import VIEW_FRAMES
        if instrument in MARKETS and frame in VIEW_FRAMES and frame not in FRAMES:
            return self.intervals.snapshot(instrument,frame)
        key = (instrument, frame)
        value = copy.deepcopy(self.cache.get(key, {"status": "warming_up", "message": "Forecast worker is collecting complete context."}))
        if instrument not in MARKETS or frame not in FRAMES:
            value = {"status": "unsupported", "message": "Select a native Delta PAXG or BTC interval: 1m, 5m, 15m, 1h, 4h or 1d."}
        if key in self.errors:
            value = {"status": "error", "message": self.errors[key]}
        now = self.clock()
        if value.get("valid_until_us") and now >= value["valid_until_us"]:
            value["status"] = "expired"
        elif value.get('origin_end_us') and now >= value['origin_end_us'] + FRAMES[frame] * 1_000_000:
            value['status'] = 'input_stale'
            value['message'] = 'A newer completed input is overdue. Saved forecasts remain available for review.'
        value["server_us"] = now
        value["live_orders_enabled"] = False
        return value
