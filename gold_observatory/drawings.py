"""User-authored chart geometry. Coordinates are market time and price."""
from typing import Literal

from pydantic import Field, model_validator

from .models import StrictModel, INSTRUMENTS
from .timeframes import VIEW_FRAMES
from .trade_flow import TRADE_FRAMES


class Anchor(StrictModel):
    time_us: int = Field(gt=0, lt=32_503_680_000_000_000)
    price: float = Field(gt=0)


class DrawingInput(StrictModel):
    instrument: str
    timeframe: str
    kind: Literal["horizontal", "vertical", "trend", "arrow", "rectangle", "leg", "position", "fib", "text", "price_note", "path", "curve", "channel", "regression", "price_range", "date_range", "fixed_profile", "anchored_profile"]
    label: str = Field(default="Custom drawing", min_length=1, max_length=80)
    anchors: list[Anchor] = Field(min_length=1, max_length=64)
    color: str = Field(default="gold", pattern=r"^(gold|green|red|blue|#[0-9a-fA-F]{6})$")
    all_frames: bool = True
    extend_right: bool = True
    reward_multiple: float = Field(default=2,ge=0.5,le=10)
    position_side: Literal['auto','long','short'] = 'auto'
    target_price: float | None = Field(default=None,gt=0)
    locked: bool = False
    hidden: bool = False
    text: str = Field(default="", max_length=500)
    font_size: int = Field(default=12, ge=9, le=28)
    line_width: int = Field(default=1, ge=1, le=4)
    line_style: Literal['solid', 'dashed', 'dotted'] = 'solid'
    profile_bins: int = Field(default=32, ge=8, le=80)
    fib_levels: list[float] = Field(default_factory=lambda:[0,.236,.382,.5,.618,.786,1], min_length=2,max_length=16)
    mtl_frames: list[str] | None = Field(default=None,max_length=23)
    mtl_outside: bool = False
    mtl_extend_boxes: bool = False
    mtl_hidden: list[str] = Field(default_factory=list,max_length=100)

    @model_validator(mode="after")
    def geometry(self):
        if self.instrument not in INSTRUMENTS or not (self.timeframe in VIEW_FRAMES or self.instrument.startswith('delta:') and self.timeframe in TRADE_FRAMES):
            raise ValueError("Unknown market or timeframe")
        if self.kind=='leg' and self.timeframe in TRADE_FRAMES:
            raise ValueError('MTL legs require native minute or higher candle history')
        single = self.kind in ('horizontal','vertical','text','price_note','anchored_profile')
        count = 1 if single else 3 if self.kind in ('curve','channel') else 2
        if (self.kind == 'path' and len(self.anchors)<2) or (self.kind!='path' and len(self.anchors)!=count):
            raise ValueError("Incorrect anchor count")
        if self.kind in ("trend", "leg", "channel", "regression", "fixed_profile", "date_range") and self.anchors[0].time_us == self.anchors[1].time_us:
            raise ValueError("Choose two different candle times")
        if self.kind=='position':
            entry,stop=(a.price for a in self.anchors)
            target=self.target_price if self.target_price is not None else entry+(entry-stop)*self.reward_multiple
            side=self.position_side if self.position_side!='auto' else ('long' if entry>stop else 'short')
            if target<=0 or not (stop<entry<target if side=='long' else target<entry<stop):
                raise ValueError('Long requires stop < entry < target; Short requires target < entry < stop')
        if self.kind=='fib' and self.anchors[0].price==self.anchors[1].price:
            raise ValueError('Choose two different Fibonacci prices')
        if any(not 0 <= r <= 4 for r in self.fib_levels) or len(set(self.fib_levels))!=len(self.fib_levels):
            raise ValueError('Fibonacci ratios must be unique, finite and between 0 and 4')
        if self.kind=='fib' and any(self.anchors[1].price+(self.anchors[0].price-self.anchors[1].price)*r<=0 for r in self.fib_levels):
            raise ValueError('Fibonacci levels must have positive prices')
        if self.mtl_frames is not None and (len(set(self.mtl_frames))!=len(self.mtl_frames) or any(f not in VIEW_FRAMES for f in self.mtl_frames)):
            raise ValueError('Choose unique supported MTL timeframes')
        if any(len(x)>64 for x in self.mtl_hidden):
            raise ValueError('Invalid MTL zone identifier')
        return self
