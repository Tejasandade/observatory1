"""Offline reproducibility tools, deliberately separate from live inference."""
import hashlib
import json
import sqlite3
import platform
from importlib.metadata import version
from pathlib import Path

from .instruments import INSTRUMENTS
from .features import MarketEngine, FEATURE_VERSION, DETECTOR_VERSION, PARAMETERS
from .models import Event, canonical, now_us
from .storage_health import unpack_raw


def export_dataset(database: str, destination: str):
    """Consistent SQLite read snapshot, JSONL and checksums, no lost revisions.

    Exports licensed data for local research only; never publicly redistributed
    by this application. Exports are immutable: an existing directory is refused.
    """
    target = Path(destination)
    target.mkdir(parents=True, exist_ok=False)
    db = sqlite3.connect(f"{Path(database).resolve().as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    from .raw_archive import RawArchiveReader
    raw_reader=RawArchiveReader(db)
    from .autonomous import VERSION as DECISION_VERSION, PARAMETERS as DECISION_PARAMETERS
    manifest = {"created_us": now_us(), "schema_version": 6, "feature_version": FEATURE_VERSION,
                "independent_decision_version":DECISION_VERSION,"independent_decision_parameters":DECISION_PARAMETERS,
                "detector_version": DETECTOR_VERSION, "parameters": PARAMETERS,
                "point_in_time_rule": "Features require available_us <= decision_time. Use latest eligible revision per instrument/timeframe/event_us. Never join on event time alone.",
                "limitations": ["Backfill received today was not available historically in this system.", "XM demo bars use an estimated broker clock mapping; raw source timestamps are preserved. Do not treat them as verified UTC for cross-market timing or execution validation.", "XM volume is quote-update count, not traded volume; demo results do not establish client execution parity.", "Independent paper labels are sampled quote outcomes under declared cost scenarios, not broker fills, execution backtests or validated edge.", "Trade receipts may contain duplicates and gaps.", "Raw data usage remains subject to provider terms."], "files": {}, "implementation": {},
                "instruments": INSTRUMENTS, "python": platform.python_version(), "dependencies": {name: version(name) for name in ("fastapi", "pydantic", "httpx", "websockets")}}
    (target / "implementation").mkdir()
    for source in sorted(Path(__file__).parent.glob("*.py")):
        content = source.read_bytes()
        (target / "implementation" / source.name).write_bytes(content)
        manifest["implementation"][source.name] = hashlib.sha256(content).hexdigest()
    try:
        db.execute("BEGIN")
        tables = [("raw_messages", "id"), ("events", "seq"), ("features", "seq"), ("quality_issues", "id"), ("levels", "seq")]
        for extra in ("drawings", "paper_signals", "open_interest", "trade_theses", "entry_assessments", "market_assessments", "decision_evidence", "autonomous_updates", "cost_profiles", "forecast_runs", "forecast_outcomes", "forecast_targets", "minute_forecasts", "minute_forecast_outcomes", "price_range_issues", "price_range_outcomes"):
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (extra,)).fetchone():
                tables.append((extra, "seq"))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='clock_calibrations'").fetchone():
            tables.append(('clock_calibrations','id'))
        for table, order in tables:
            file = target / f"{table}.jsonl"
            count, checksum = 0, hashlib.sha256()
            with file.open("wb") as out:
                for row in db.execute(f"SELECT * FROM {table} ORDER BY {order}"):
                    data = dict(row)
                    if table == 'raw_messages':
                        data['body'] = raw_reader.unpack(data['body'],data['id'],data['body_hash'])
                    if table in ('forecast_runs', 'forecast_outcomes', 'forecast_targets', 'minute_forecasts', 'minute_forecast_outcomes', 'price_range_issues', 'price_range_outcomes'):
                        data['body'] = unpack_raw(data['body'])
                    if "body" in data and table != "raw_messages":
                        data["body"] = json.loads(data["body"])
                    encoded = (canonical(data) + "\n").encode()
                    out.write(encoded)
                    checksum.update(encoded)
                    count += 1
            manifest["files"][file.name] = {"rows": count, "sha256": checksum.hexdigest()}
        (target / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    finally:
        db.close()
    return manifest


def verify_export(destination: str):
    target = Path(destination)
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    if manifest["feature_version"] != FEATURE_VERSION or manifest["parameters"] != PARAMETERS:
        raise ValueError("Use the recorded feature implementation/version to replay this dataset")
    for name, expected_hash in manifest.get("implementation", {}).items():
        if Path(name).name != name:
            raise ValueError("Unsafe implementation filename")
        if hashlib.sha256((target / "implementation" / name).read_bytes()).hexdigest() != expected_hash:
            raise ValueError("Implementation archive checksum mismatch")
        if name in ("features.py", "models.py") and hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() != expected_hash:
            raise ValueError("Replay requires the archived models and feature implementation")
    for name, metadata in manifest["files"].items():
        if Path(name).name != name:
            raise ValueError("Unsafe manifest filename")
        checksum = hashlib.sha256()
        with (target / name).open("rb") as file:
            for chunk in iter(lambda: file.read(1 << 20), b""):
                checksum.update(chunk)
        if checksum.hexdigest() != metadata["sha256"]:
            raise ValueError(f"Checksum mismatch: {name}")
    engine, generated = MarketEngine(), set()
    with (target / "events.jsonl").open(encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            event = Event.model_validate(row["body"])
            if event.identity() != row["id"]:
                raise ValueError("Normalized event identity mismatch")
            generated.update(f["id"] for f in engine.apply(event))
    stored = set()
    with (target / "features.jsonl").open(encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            if row["body"]["feature_version"] == FEATURE_VERSION:
                feature = dict(row["body"])
                feature_id = feature.pop("id")
                if feature_id != row["id"] or hashlib.sha256(canonical(feature).encode()).hexdigest() != feature_id:
                    raise ValueError("Stored feature identity mismatch")
                stored.add(row["id"])
    if generated != stored:
        raise ValueError(f"Feature replay mismatch: {len(generated - stored)} missing / {len(stored - generated)} extra")
    oi_count = 0
    if "open_interest.jsonl" in manifest["files"]:
        from .open_interest import normalize_oi
        from .providers import Packet
        oi_rows = [json.loads(line) for line in (target/"open_interest.jsonl").read_text(encoding="utf-8").splitlines()]
        needed = {x["raw_id"] for x in oi_rows}
        packets = {}
        with (target/"raw_messages.jsonl").open(encoding="utf-8") as file:
            for line in file:
                row = json.loads(line)
                if row["id"] in needed:
                    packets[row["id"]] = row
        for row in oi_rows:
            raw = packets[row["raw_id"]]
            packet = Packet(raw["source"],raw["channel"],json.loads(raw["body"]),raw["received_us"],historical=row["body"]["historical"],instrument=raw.get("instrument"))
            if row["body"] not in normalize_oi(packet):
                raise ValueError("Open interest does not reproduce from its raw provider packet")
        oi_count = len(oi_rows)
    assessment_count = 0
    if 'clock_calibrations.jsonl' in manifest['files']:
        calibrations={}
        for line in (target/'clock_calibrations.jsonl').read_text(encoding='utf-8').splitlines():
            record=json.loads(line);body=dict(record['body']);identifier=body.pop('id')
            if identifier!=record['id'] or hashlib.sha256(canonical(body).encode()).hexdigest()!=identifier:
                raise ValueError('Clock calibration identity mismatch')
            calibrations[identifier]=body
        with (target/'raw_messages.jsonl').open(encoding='utf-8') as file:
            for line in file:
                r=json.loads(line)
                if r.get('clock_id') and (r['clock_id'] not in calibrations or r.get('host_received_us') is None):
                    raise ValueError('Raw message timing provenance is incomplete')
    if 'market_assessments.jsonl' in manifest['files']:
        from .market_analyst import closed_assessment
        assessments = [json.loads(line)['body'] for line in (target/'market_assessments.jsonl').read_text(encoding='utf-8').splitlines()]
        needed = {i for a in assessments for i in a['input_event_ids']}
        inputs = {}
        with (target/'events.jsonl').open(encoding='utf-8') as file:
            for line in file:
                r = json.loads(line)
                if r['id'] in needed:
                    inputs[r['id']] = Event.model_validate(r['body'])
        for a in assessments:
            if any(inputs[i].received_us > a['available_us'] for i in a['input_event_ids']):
                raise ValueError('Market assessment contains unavailable inputs')
            if closed_assessment([inputs[i] for i in a['input_event_ids']]) != a:
                raise ValueError('Market assessment does not reproduce from cited revisions')
        assessment_count = len(assessments)
    decisions=0
    if 'decision_evidence.jsonl' in manifest['files']:
        needed=set();rows=[]
        def inputs(value):
            if isinstance(value,dict):
                if 'input_event_id' in value:yield value['input_event_id']
                yield from value.get('input_event_ids',[])
                for v in value.values():yield from inputs(v)
            elif isinstance(value,list):
                for v in value:yield from inputs(v)
        for name in ('decision_evidence','autonomous_updates','cost_profiles'):
            with (target/(name+'.jsonl')).open(encoding='utf-8') as file:
                for line in file:
                    body=json.loads(line)['body'];rows.append((name,body));needed.update(inputs(body))
        cited={}
        with (target/'events.jsonl').open(encoding='utf-8') as file:
            for line in file:
                r=json.loads(line)
                if r['id'] in needed:cited[r['id']]=Event.model_validate(r['body'])
        for name,body in rows:
            check=dict(body)
            expected=check.pop('audit_hash') if name=='autonomous_updates' else check.pop('id')
            if hashlib.sha256(canonical(check).encode()).hexdigest()!=expected:
                raise ValueError('Independent decision/profile audit hash mismatch')
            available=body.get('available_us',body.get('updated_us',body.get('configured_us')))
            for identifier in inputs(body):
                e=cited.get(identifier)
                if not e or e.received_us>available or e.event_us>available:
                    raise ValueError('Independent decision contains unavailable or missing source evidence')
            if name=='decision_evidence':
                decisions+=1
                for key in ('decision_feature','prior_feature'):
                    f=body.get(key)
                    if f and analyze_decision_feature(f,cited)!=f:
                        raise ValueError('Independent decision feature does not reproduce')
    return {"status": "verified", "feature_revisions": len(stored), "oi_revisions":oi_count,"independent_decisions":decisions,
            "market_assessments":assessment_count,"projection_sha256": engine.fingerprint()}


def analyze_decision_feature(feature, cited):
    from .features import analyze
    return analyze([cited[i] for i in feature['input_event_ids']])
