import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from gold_observatory.app import create_app
from gold_observatory.features import MarketEngine, analyze
from gold_observatory.models import Book, Candle, Event, LevelInput, iso_us
from gold_observatory.providers import FeedError, Packet, get_json, normalize, safe_error
from gold_observatory.research import export_dataset, verify_export
from gold_observatory.runtime import Runtime
from gold_observatory.storage import Store

BASE = iso_us("2026-10-01T00:00:00Z")


def event(i, close=None, volume=10, received=None, **kwargs):
    price = 4000 + i if close is None else close
    start = BASE + i * 60_000_000
    payload = Candle(timeframe="1m", start_us=start, end_us=start + 60_000_000,
                     open=price, high=price + 1, low=price - 1, close=price,
                     volume=volume, volume_unit="contracts" if volume is not None else None,
                     complete=True, price_basis="venue_trades")
    return Event(instrument="delta:PAXGUSD", event_us=payload.end_us,
                 received_us=received or payload.end_us + 10_000_000,
                 channel="candles:1m", payload=payload, **kwargs)


def test_explicit_timestamp_units_and_timezone():
    assert iso_us("2026-10-01T05:30:00.123456+05:30") == BASE + 123456
    with pytest.raises(ValueError):
        iso_us("2026-10-01T00:00:00")


@pytest.mark.parametrize("change", [{"high": 1}, {"close": float("nan")}, {"volume": -1}, {"start_us": BASE + 1}, {"volume_unit": None}])
def test_invalid_candles_rejected(change):
    with pytest.raises(ValidationError):
        Candle.model_validate({**event(0).payload.model_dump(), **change})


def test_future_and_crossed_data_rejected():
    e = event(0)
    with pytest.raises(ValidationError):
        Event.model_validate({**e.model_dump(), "received_us": BASE})
    with pytest.raises(ValidationError):
        Book(bids=[{"price": 4001, "size": 1}], asks=[{"price": 4000, "size": 1}], coverage="rest_snapshot")


def test_no_spot_volume():
    with pytest.raises(ValidationError):
        Event.model_validate({**event(0).model_dump(), "instrument": "tiingo:XAUUSD"})


def test_feature_reference_excludes_current_bar():
    bars = [event(i) for i in range(20)] + [event(20, close=4100, volume=100)]
    f = analyze(bars)
    assert f["observation"]["prior_atr14"] == 2
    assert f["observation"]["prior_high20"] == 4020
    assert f["observation"]["relative_volume20"] == 10
    assert f["observation"]["efficiency20"] == 1
    assert "close_above_prior_range" in f["interpretation"]["patterns"]
    assert f["prediction"]["status"] == "not_validated"
    assert "probability" not in json.dumps(f)


def test_zero_ranges_do_not_invent_ratios():
    bars = [event(i, close=4000, volume=0) for i in range(21)]
    bars = [Event.model_validate({**e.model_dump(), "payload": {**e.payload.model_dump(), "high": 4000, "low": 4000}}) for e in bars]
    f = analyze(bars)
    assert f["observation"]["body_ratio"] is None
    assert f["observation"]["range_to_prior_atr"] is None
    assert f["observation"]["relative_volume20"] is None
    assert f["observation"]["rolling20_bar_weighted_price_proxy"] is None


def test_gap_resets_warmup_and_no_forward_fill():
    engine = MarketEngine()
    for i in list(range(25)) + [26]:
        engine.apply(event(i))
    feature = engine.features[("delta:PAXGUSD", "1m")][-1]
    assert feature["quality"]["contiguous_prior_bars"] == 0
    assert not feature["quality"]["ready"]
    assert len(engine.series[("delta:PAXGUSD", "1m")]) == 26


def test_future_bars_do_not_repaint_prior_features():
    engine = MarketEngine()
    for i in range(30):
        engine.apply(event(i))
    before = [f["id"] for f in engine.features[("delta:PAXGUSD", "1m")]]
    for i in range(30, 50):
        engine.apply(event(i, close=5000))
    assert before == [f["id"] for f in engine.features[("delta:PAXGUSD", "1m")]][:30]


def test_delayed_correction_preserves_knowledge_time_and_revision(tmp_path):
    store, engine = Store(str(tmp_path / "db.sqlite3")), MarketEngine()
    for i in range(30):
        store.ingest(event(i), None, engine)
    old = engine.features[("delta:PAXGUSD", "1m")][-1]
    correction_time = BASE + 100 * 60_000_000
    corrected = event(15, close=4500, received=correction_time)
    assert store.ingest(corrected, None, engine)
    new = engine.features[("delta:PAXGUSD", "1m")][-1]
    assert new["id"] != old["id"]
    assert new["available_us"] == correction_time
    assert store.db.execute("SELECT COUNT(*) FROM features WHERE id IN (?,?)", (old["id"], new["id"])).fetchone()[0] == 2
    replayed = store.replay(MarketEngine())
    assert replayed.fingerprint() == engine.fingerprint()
    store.close()


def test_duplicates_idempotent_and_late_bars_ordered():
    store, engine = Store(":memory:"), MarketEngine()
    for i in [0, 2, 1]:
        store.ingest(event(i), None, engine)
    assert not store.ingest(event(1, received=BASE + 300_000_000), None, engine)
    assert [e.payload.start_us for e in engine.series[("delta:PAXGUSD", "1m")]] == [BASE + i * 60_000_000 for i in range(3)]
    store.close()


def test_provider_reverting_to_an_old_value_is_a_new_revision():
    store, engine = Store(":memory:"), MarketEngine()
    assert store.ingest(event(0, close=4000), None, engine)
    assert store.ingest(event(0, close=4001, received=BASE + 100_000_000), None, engine)
    assert store.ingest(event(0, close=4000, received=BASE + 110_000_000), None, engine)
    assert not store.ingest(event(0, close=4000, received=BASE + 120_000_000), None, engine)
    assert engine.series[("delta:PAXGUSD", "1m")][0].payload.close == 4000
    assert store.stats()["events"] == 3
    assert store.replay(MarketEngine()).fingerprint() == engine.fingerprint()
    store.close()


def test_delta_live_shapes_and_incomplete_bars():
    body = {"success": True, "result": [{"time": BASE // 1_000_000, "open": 4000, "high": 4002, "low": 3999, "close": 4001, "volume": 20}]}
    assert normalize(Packet("delta", "candles:1m", body, BASE + 62_000_000)) == []
    e = normalize(Packet("delta", "candles:1m", body, BASE + 66_000_000))[0]
    assert e.payload.volume_unit == "contracts"
    assert e.event_us == BASE + 60_000_000
    book = {"type": "ob_l2", "sy": "PAXGUSD", "lts": BASE, "ts": BASE + 1000, "a": [["4001", "12"]], "b": [["4000", "10"]]}
    assert normalize(Packet("delta", "ob_l2", book, BASE + 2000))[0].event_us == BASE
    trade = {"type": "trades", "sy": "PAXGUSD", "p": "4000", "s": 3, "r": "t", "t": BASE, "ts": BASE + 1000}
    a = normalize(Packet("delta", "trades", trade, BASE + 2000))[0]
    b = normalize(Packet("delta", "trades", trade, BASE + 3000))[0]
    assert a.payload.side == "buy" and a.event_us == BASE
    assert a.identity() != b.identity()  # Do not collapse distinct identical fills.
    trade["r"] = "?"
    assert normalize(Packet("delta", "trades", trade, BASE + 2000))[0].payload.side == "unknown"


def test_tiingo_fixture_never_manufactures_volume():
    body = [{"ticker": "xauusd", "date": "2026-10-01T00:00:00Z", "open": 4000, "high": 4002, "low": 3999, "close": 4001, "volume": 999}]
    e = normalize(Packet("tiingo", "candles:1m", body, BASE + 70_000_000))[0]
    assert e.payload.volume is None
    quote = [{"ticker": "xauusd", "quoteTimestamp": "2026-10-01T00:00:00Z", "bidPrice": 4000, "askPrice": 4001}]
    assert normalize(Packet("tiingo", "quote", quote, BASE + 1000))[0].payload.bid == 4000


def test_rest_trade_sample_keeps_identity_and_roles_separate():
    rows = [{"symbol": "PAXGUSD", "timestamp": BASE, "price": "4000", "size": 25, "buyer_role": "taker", "seller_role": "maker"}]
    result = normalize(Packet("delta", "trades_rest", {"success": True, "result": rows}, BASE + 1000))[0]
    assert result.payload.kind == "trade_snapshot"
    assert result.payload.trades[0].payload.side == "buy"
    engine = MarketEngine()
    engine.apply(result)
    assert not engine.trades  # A REST sample is never a complete execution stream.


def test_rejection_is_auditable_and_does_not_crash_engine(tmp_path):
    rt = Runtime(str(tmp_path / "db.sqlite3"), offline=True)
    rt.accept(Packet("delta", "ob_l2", {"sy": "wrong"}, BASE))
    assert rt.store.stats()["raw_messages"] == 1
    assert rt.store.stats()["quality_issues"] == 1
    assert rt.store.stats()["events"] == 0
    assert rt.fatal is None
    rt.store.close()


def test_nonfinite_payload_is_archived_then_quarantined(tmp_path):
    rt = Runtime(str(tmp_path / "db.sqlite3"), offline=True)
    body = {"sy": "PAXGUSD", "lts": BASE, "b": [[float("nan"), 1]], "a": [[4000, 1]]}
    rt.accept(Packet("delta", "ob_l2", body, BASE + 1000))
    assert rt.store.stats()["raw_messages"] == 1
    assert rt.store.stats()["quality_issues"] == 1
    assert rt.fatal is None
    target = str(tmp_path / "quarantine-export")
    export_dataset(str(tmp_path / "db.sqlite3"), target)
    assert verify_export(target)["status"] == "verified"
    rt.store.close()


def test_provider_rate_limits_honor_reset_and_hide_response_details():
    async def run():
        transport = httpx.MockTransport(lambda request: httpx.Response(429, headers={"Retry-After": "9", "X-RATE-LIMIT-RESET": "20000"}, json={"secret": "not-for-logs"}))
        async with httpx.AsyncClient(transport=transport) as client:
            with pytest.raises(FeedError) as exc:
                await get_json(client, "https://example.invalid/market")
            assert exc.value.delay == 20
            assert "not-for-logs" not in safe_error(exc.value)
    asyncio.run(run())


def test_provider_authentication_error_has_slow_retry():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(401))) as client:
            with pytest.raises(FeedError) as exc:
                await get_json(client, "https://example.invalid/market")
            assert exc.value.delay == 300
    asyncio.run(run())


def test_capture_storage_failure_is_explicit(tmp_path, monkeypatch):
    rt = Runtime(str(tmp_path / "db.sqlite3"), offline=True)
    def fail(*args):
        raise OSError("disk unavailable")
    monkeypatch.setattr(rt.store, "raw", fail)
    async def run():
        await rt.queue.put(Packet("delta", "book_rest", {}, BASE))
        await rt.consume()
    asyncio.run(run())
    assert rt.fatal and "Capture stopped" in rt.fatal
    rt.store.close()


def test_health_separates_transport_from_market_age(tmp_path):
    rt = Runtime(str(tmp_path / "db.sqlite3"), offline=False)
    rt.health[("delta:PAXGUSD", "book_full")].update(received_us=BASE + 100_000_000, event_us=BASE)
    row = next(h for h in rt.health_snapshot(BASE + 101_000_000) if h["source"] == "delta" and h["channel"] == "book_full")
    assert row["status"] == "stale" and row["receipt_age_s"] == 1
    rt.store.close()


def test_export_checksums_and_replay(tmp_path):
    database = str(tmp_path / "db.sqlite3")
    store, engine = Store(database), MarketEngine()
    for i in range(40):
        store.ingest(event(i), None, engine)
    target = str(tmp_path / "export")
    manifest = export_dataset(database, target)
    assert manifest["files"]["events.jsonl"]["rows"] == 40
    assert verify_export(target)["projection_sha256"] == engine.fingerprint()
    with pytest.raises(FileExistsError):
        export_dataset(database, target)
    with (tmp_path / "export" / "events.jsonl").open("a") as f:
        f.write("{}\n")
    with pytest.raises(ValueError, match="Checksum"):
        verify_export(target)
    store.close()


def test_http_workstation_levels_and_local_security(tmp_path):
    with TestClient(create_app(str(tmp_path / "db.sqlite3"), offline=True)) as client:
        assert client.get("/").status_code == 200
        state = client.get("/api/state").json()
        assert state["offline"] and state["candles"] == []
        assert client.get("/api/state?instrument=unknown").status_code == 400
        assert client.get("/api/health").json()["status"] == "running"
        level = {"instrument": "delta:PAXGUSD", "label": "Client FVG", "type": "FVG", "timeframe": "4h", "lower": 4000, "upper": 4005}
        assert client.post("/api/levels", json=level, headers={"Origin": "https://evil.example"}).status_code == 403
        assert client.post("/api/levels", json={**level, "lower": 5000}).status_code == 422
        response = client.post("/api/levels", json=level)
        assert response.status_code == 201
        level_id = response.json()["id"]
        assert len(client.get("/api/state").json()["levels"]) == 1
        assert client.get("/api/state?instrument=tiingo:XAUUSD").json()["levels"] == []
        assert client.post(f"/api/levels/{level_id}/archive", json={}).status_code == 200
        assert client.get("/api/state").json()["levels"] == []
        assert "frame-ancestors 'none'" in client.get("/").headers["Content-Security-Policy"]
        assert client.get("/", headers={"Host": "evil.example"}).status_code == 400
