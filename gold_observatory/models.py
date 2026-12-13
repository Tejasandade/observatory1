"""Provider-independent, explicitly timed market facts. Prices are USD quotes.

Integer UTC microseconds preserve the provider precision without floating-point
timestamp roundoff. Receipt time is local knowledge time, never event time.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator
from .timeframes import VIEW_FRAMES

FRAMES = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}
from .instruments import INSTRUMENTS


def now_us() -> int:
    from .clock import CLOCK
    return CLOCK.now_us()


def iso_us(value: str) -> int:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Timestamp must carry a timezone")
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    delta = dt.astimezone(timezone.utc) - epoch
    return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)


class Candle(StrictModel):
    kind: Literal["candle"] = "candle"
    timeframe: str
    start_us: int = Field(gt=0)
    end_us: int = Field(gt=0)
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: float | None = Field(default=None, ge=0)
    volume_unit: Literal["contracts", "ticks"] | None = None
    complete: bool
    price_basis: Literal["venue_trades", "reference_ohlc", "broker_bid"]
    interval_basis: Literal["utc", "broker_session_estimate"] = "utc"
    clock_offset_s: int = 0

    @model_validator(mode="after")
    def valid_candle(self):
        broker_calendar = self.timeframe in ('1w','1M') and self.interval_basis=='broker_session_estimate' and self.price_basis=='broker_bid'
        if self.timeframe not in FRAMES and not broker_calendar:
            raise ValueError("Unsupported timeframe")
        if broker_calendar:
            from .timeframes import broker_bounds
            shift=self.clock_offset_s*1_000_000
            start,end=broker_bounds(self.start_us+shift,self.timeframe)
            if (self.start_us,self.end_us)!=(start-shift,end-shift):
                raise ValueError('Broker calendar bars must match their source-session period')
            duration=self.end_us-self.start_us
        else:
            duration = FRAMES[self.timeframe] * 1_000_000
        if self.interval_basis == 'utc' and self.clock_offset_s:
            raise ValueError('UTC intervals cannot carry a broker clock shift')
        if self.volume_unit == 'ticks' and (self.volume is None or self.volume != int(self.volume)):
            raise ValueError('Broker tick counts must be whole numbers')
        if self.end_us - self.start_us != duration or (self.interval_basis == "utc" and self.start_us % duration):
            raise ValueError("Candle must be aligned to the UTC interval")
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("Inconsistent OHLC")
        if (self.volume is None) != (self.volume_unit is None):
            raise ValueError("Volume must carry its unit")
        return self


class Quote(StrictModel):
    kind: Literal["quote"] = "quote"
    bid: float = Field(gt=0)
    ask: float = Field(gt=0)

    @model_validator(mode="after")
    def uncrossed(self):
        if self.bid > self.ask:
            raise ValueError("Crossed quote")
        return self


class BookLevel(StrictModel):
    price: float = Field(gt=0)
    size: float = Field(gt=0)


class Book(StrictModel):
    kind: Literal["book"] = "book"
    bids: list[BookLevel] = Field(min_length=1, max_length=20_000)
    asks: list[BookLevel] = Field(min_length=1, max_length=20_000)
    size_unit: Literal["contracts"] = "contracts"
    coverage: Literal["top_15_snapshot", "rest_snapshot", "full_book_checked"]
    sequence: int | None = Field(default=None, ge=0)
    checksum: int | None = Field(default=None, ge=0, le=0xffffffff)

    @model_validator(mode="after")
    def ordered(self):
        if self.coverage != 'full_book_checked' and max(len(self.bids),len(self.asks)) > 100:
            raise ValueError('Snapshot depth budget exceeded')
        if self.coverage == 'full_book_checked' and (self.sequence is None or self.checksum is None):
            raise ValueError('Checked full book requires sequence and checksum')
        bp, ap = [x.price for x in self.bids], [x.price for x in self.asks]
        if bp != sorted(set(bp), reverse=True) or ap != sorted(set(ap)) or bp[0] >= ap[0]:
            raise ValueError("Unsorted, duplicate, locked or crossed book")
        return self


class Trade(StrictModel):
    kind: Literal["trade"] = "trade"
    price: float = Field(gt=0)
    size: float = Field(gt=0)
    side: Literal["buy", "sell", "unknown"] = "unknown"
    size_unit: Literal["contracts"] = "contracts"
    identity_quality: Literal["provider_id", "unsequenced"] = "unsequenced"


class TradePrint(StrictModel):
    event_us: int = Field(gt=0)
    payload: Trade


class TradeSnapshot(StrictModel):
    kind: Literal["trade_snapshot"] = "trade_snapshot"
    trades: list[TradePrint] = Field(min_length=1, max_length=1000)
    coverage: Literal["recent_rest_sample"] = "recent_rest_sample"


Payload = Annotated[Union[Candle, Quote, Book, Trade, TradeSnapshot], Field(discriminator="kind")]
PAYLOAD = TypeAdapter(Payload)


class Event(StrictModel):
    schema_version: Literal[1] = 1
    instrument: str
    event_us: int = Field(gt=0)
    received_us: int = Field(gt=0)
    channel: str
    native_id: str | None = None
    ingest_revision: int = Field(default=0, ge=0)
    historical: bool = False
    payload: Payload

    @model_validator(mode="after")
    def valid_event(self):
        if self.instrument not in INSTRUMENTS:
            raise ValueError("Unknown instrument")
        if self.event_us > self.received_us + 5_000_000:
            raise ValueError("Future event timestamp / clock skew exceeds 5s")
        if isinstance(self.payload, TradeSnapshot):
            if self.event_us != max(t.event_us for t in self.payload.trades):
                raise ValueError("Trade snapshot timestamp must equal latest included trade")
        if isinstance(self.payload, Candle):
            if self.instrument.startswith('mt5:') and (self.payload.price_basis != 'broker_bid' or self.payload.volume_unit != 'ticks' or self.payload.interval_basis != 'broker_session_estimate'):
                raise ValueError('XM bars require explicit Bid, broker-session and tick-count semantics')
            if not self.instrument.startswith('mt5:') and self.payload.price_basis == 'broker_bid':
                raise ValueError('Broker Bid price basis requires a broker feed')
            if self.payload.interval_basis != "utc" and not self.instrument.startswith("mt5:"):
                raise ValueError("Broker session intervals require a broker feed")
            if self.payload.volume_unit == "ticks" and not self.instrument.startswith("mt5:"):
                raise ValueError("Tick volume requires an explicitly labeled broker feed")
            if self.payload.complete and self.payload.end_us > self.received_us:
                raise ValueError("Future completed candle")
            if self.event_us != self.payload.end_us:
                raise ValueError("Candle event time must equal interval end")
            if self.instrument.startswith("tiingo:") and self.payload.volume is not None:
                raise ValueError("OTC reference volume is unavailable")
        return self

    def identity(self) -> str:
        # Unsequenced trades cannot be deduplicated safely by price/size/time:
        # two real executions may be identical. Preserve receipts and flag them.
        data = self.model_dump(exclude={"received_us", "historical"})
        # Preserve the identities of already archived v1 UTC observations.
        if isinstance(self.payload, Candle) and self.payload.interval_basis == "utc":
            data["payload"].pop("interval_basis", None)
            data["payload"].pop("clock_offset_s", None)
        if isinstance(self.payload, Book) and self.payload.coverage != 'full_book_checked':
            data['payload'].pop('sequence', None)
            data['payload'].pop('checksum', None)
        if not self.ingest_revision:
            data.pop("ingest_revision")
        if isinstance(self.payload, Trade) and self.native_id is None:
            data["received_us"] = self.received_us
        return digest(data)


class LevelInput(StrictModel):
    instrument: str
    label: str = Field(min_length=1, max_length=80)
    type: Literal["FVG", "order_block", "C1", "C2", "swing", "custom"] = "custom"
    direction: Literal["bullish", "bearish", "neutral"] = "neutral"
    timeframe: str
    lower: float = Field(gt=0)
    upper: float = Field(gt=0)
    notes: str = Field(default="", max_length=1000)
    methodology_version: str = Field(default="manual-v1", min_length=1, max_length=80)

    @model_validator(mode="after")
    def valid_level(self):
        if self.instrument not in INSTRUMENTS or self.timeframe not in VIEW_FRAMES or self.lower > self.upper:
            raise ValueError("Invalid instrument, timeframe or zone bounds")
        return self
