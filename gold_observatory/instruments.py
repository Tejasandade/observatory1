"""Explicit venue instruments; an asset name alone is never a feed identity.

Register another supported USD perpetual here without changing feature, drawing,
history or UI code. A new provider/asset class requires its own tested adapter and
unit semantics; registry membership does not invent unavailable capabilities.
"""
from dataclasses import dataclass, asdict
import re


@dataclass(frozen=True)
class Instrument:
    source: str
    symbol: str
    name: str
    market: str
    asset_class: str
    note: str
    paper_enabled: bool = False
    quote_currency: str = "USD"

    @property
    def identity(self):
        return f"{self.source}:{self.symbol}"

    def metadata(self):
        venue = self.source == "delta"
        broker = self.source == "mt5"
        return {**asdict(self), "id": self.identity,
                "selector_label": "XM demo - GOLD.i# CFD" if broker else f"{self.source.title()} - {self.symbol} " + ("perpetual" if venue else "reference"),
                "price_basis": "XM broker Bid candles" if broker else "venue trades" if venue else "provider reference OHLC",
                "volume_unit": "ticks" if broker else "contracts" if venue else None,
                "volume_label": "XM Broker Tick Volume" if broker else "Venue traded volume" if venue else "Volume unavailable",
                "activity_note": "Quote updates, not executed trade volume. No verified trade tape, depth or OI." if broker else "Executed contracts at this venue" if venue else "No verified volume",
                "ruler_unit": "price units" if self.asset_class == "crypto" else "pips",
                "ruler_size": 1 if self.asset_class == "crypto" else 0.1,
                "capabilities": {"candles": True, "quote": True, "order_book": venue,
                                 "trades": venue, "open_interest": venue, "volume": venue or broker},
                "contract_type": "broker_cfd_demo" if broker else "perpetual_futures" if venue else None}


def build_registry(specs):
    result = {}
    for spec in specs:
        if spec.source not in ("delta", "tiingo", "mt5") or spec.quote_currency != "USD":
            raise ValueError("Provider or currency requires a tested adapter")
        if spec.source == "tiingo" and spec.symbol != "XAUUSD":
            raise ValueError("This Tiingo adapter currently verifies XAUUSD only")
        if spec.source == "mt5" and spec.symbol != "GOLD.i#":
            raise ValueError("Only the verified XM demo symbol is supported by this adapter")
        if spec.source != "mt5" and not re.fullmatch(r"[A-Z0-9]{3,30}", spec.symbol):
            raise ValueError("Invalid source symbol")
        if spec.source == "delta" and not spec.symbol.endswith("USD"):
            raise ValueError("This Delta adapter currently supports USD-quoted perpetuals")
        if spec.identity in result:
            raise ValueError("Duplicate venue instrument")
        result[spec.identity] = spec.metadata()
    return result


INSTRUMENTS = build_registry([
    Instrument("mt5", "GOLD.i#", "XM Gold / USD CFD · demo",
               "XM broker XAU/USD CFD - demo account", "broker_cfd",
               "XM demo broker feed. Tick volume counts quote updates, not traded gold volume. Broker clock mapping is estimated; raw timestamps are retained. No COMEX data or verified broker depth. Experimental entry rules have no demonstrated edge."),
    Instrument("delta", "PAXGUSD", "PAXG / USD perpetual",
               "Tokenized-gold derivative - Delta India", "tokenized_gold",
               "Delta PAXGUSD is a tokenized-gold perpetual. Its price, depth and activity describe this venue only. Predictive edge is unvalidated.", True),
    Instrument("delta", "BTCUSD", "BTC / USD perpetual",
               "Bitcoin derivative - Delta India", "crypto",
               "Delta BTCUSD is a separate Bitcoin perpetual market. Its depth, volume and OI belong to this venue. BTC paper rules await market-specific evaluation."),
    Instrument("tiingo", "XAUUSD", "XAU / USD reference",
               "OTC reference - Tiingo", "otc_reference",
               "XAU/USD reference observations. This feed supplies no verified venue volume, open interest or order book. It is not the client's execution feed.", True),
])


def packet_instrument(packet):
    """Legacy packets without routing retain their original gold identity.

    All new adapter packets carry an explicit instrument, especially REST OHLC
    and OI responses that omit the symbol. Never infer BTC from a naked response.
    """
    instrument = packet.instrument or {"delta": "delta:PAXGUSD", "tiingo": "tiingo:XAUUSD"}.get(packet.source)
    if instrument not in INSTRUMENTS or INSTRUMENTS[instrument]["source"] != packet.source:
        raise ValueError("Unknown instrument or inconsistent provider routing")
    return instrument
