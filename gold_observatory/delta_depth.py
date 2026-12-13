"""Delta public full-book state. Reject broken sequences/checksums before use.

Original decimal strings are retained for the exchange CRC32 calculation.
The chart journal samples validated states; it is not every 100ms update.
"""
from decimal import Decimal, InvalidOperation
import zlib


class DepthSyncError(ValueError):
    pass


class DeltaDepth:
    def __init__(self, symbol):
        self.symbol = symbol
        self.reset()

    def reset(self):
        self.bids, self.asks = {}, {}
        self.sequence = self.timestamp = self.checksum = None

    @staticmethod
    def ordered(levels, reverse=False):
        return [value for _, value in sorted(levels.items(), reverse=reverse)]

    def crc(self):
        asks = ','.join(':'.join(x) for x in self.ordered(self.asks)[:10])
        bids = ','.join(':'.join(x) for x in self.ordered(self.bids, True)[:10])
        return zlib.crc32((asks+'|'+bids).encode('utf-8')) & 0xffffffff

    def apply(self, body):
        try:
            if body['type'] != 'ob_updates' or body['sy'] != self.symbol:
                raise DepthSyncError('Unexpected full-book symbol/channel')
            action, seq, timestamp = body['action'], int(body['seq']), int(body['ts'])
            if action == 'snapshot':
                self.reset()
            elif action != 'update' or self.sequence is None or seq != self.sequence+1:
                raise DepthSyncError('Full-book sequence gap; awaiting a new snapshot')
            if timestamp <= 0 or seq < 0 or self.timestamp and timestamp < self.timestamp:
                raise DepthSyncError('Invalid full-book clock/sequence')
            for side, levels in (('b', self.bids), ('a', self.asks)):
                seen = set()
                for price, size in body[side]:
                    # JSON string spelling is part of the documented checksum.
                    if not isinstance(price, str) or not isinstance(size, str):
                        raise DepthSyncError('Full-book checksum inputs must be strings')
                    p, n = Decimal(price), Decimal(size)
                    if not p.is_finite() or not n.is_finite() or p <= 0 or n < 0 or p in seen:
                        raise DepthSyncError('Invalid full-book price/size')
                    seen.add(p)
                    if n == 0: levels.pop(p, None)
                    else: levels[p] = (price, size)
                if len(levels) > 20_000:
                    raise DepthSyncError('Full-book safety budget exceeded')
            if not self.bids or not self.asks or max(self.bids) >= min(self.asks):
                raise DepthSyncError('Empty, locked or crossed full book')
            checksum = int(body['cs'])
            if not 0 <= checksum <= 0xffffffff or self.crc() != checksum:
                raise DepthSyncError('Full-book checksum mismatch; awaiting a new snapshot')
            self.sequence, self.timestamp, self.checksum = seq, timestamp, checksum
        except (KeyError, TypeError, ValueError, InvalidOperation) as error:
            self.reset()
            if isinstance(error, DepthSyncError): raise
            raise DepthSyncError('Invalid full-book update; awaiting a new snapshot') from None

    def snapshot(self):
        if self.sequence is None:
            raise DepthSyncError('No synchronized full book')
        return dict(type='book_full', sy=self.symbol, ts=self.timestamp,
                    seq=self.sequence, cs=self.checksum,
                    b=self.ordered(self.bids, True), a=self.ordered(self.asks))
