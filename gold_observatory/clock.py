"""Application UTC estimate, checked independently of market-data timestamps.

SNTP is unauthenticated: consensus and uncertainty are recorded, not advertised
as exchange clock certification. No OS clock changes or historical retiming.
"""
import asyncio
import hashlib
import itertools
import json
import socket
import struct
import time

VERSION = 'utc-clock-v1'
SERVERS = ('time.windows.com', 'time.cloudflare.com', 'time.google.com')
NTP_EPOCH = 2_208_988_800
MAX_AGE_S = 1800


def decode_reply(data, origin, t1, t4, elapsed):
    if len(data) < 48 or data[24:32] != origin:
        raise ValueError('Invalid SNTP origin/length')
    if data[0] & 7 != 4 or data[0] >> 6 == 3 or not 1 <= data[1] <= 15:
        raise ValueError('Unsynchronized/non-server SNTP response')
    def timestamp(at):
        seconds, fraction = struct.unpack_from('!II', data, at)
        return seconds - NTP_EPOCH + fraction / 2**32
    t2, t3 = timestamp(32), timestamp(40)
    delay = elapsed - (t3-t2)
    dispersion = struct.unpack_from('!I', data, 8)[0]/65536
    if abs((t4-t1)-elapsed) > .1 or not 0 <= delay <= 1 or t3 < t2 or dispersion > 1:
        raise ValueError('Unstable or imprecise SNTP sample')
    offset = ((t2-t1)+(t3-t4))/2
    if abs(offset) > 60:
        raise ValueError('Clock error exceeds automatic correction limit')
    return {'offset_s': offset, 'uncertainty_s': delay/2+dispersion+.005,
            'delay_s': delay, 'stratum': data[1]}


def probe(server):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(2)
        sock.connect((server, 123))
        t1, m1 = time.time(), time.perf_counter()
        seconds = t1+NTP_EPOCH
        origin = struct.pack('!II', int(seconds), int((seconds % 1)*2**32))
        request = bytearray(48)
        request[0], request[40:48] = 0x23, origin
        sock.send(request)
        data = sock.recv(512)
        t4, m4 = time.time(), time.perf_counter()
        return {'server': server, **decode_reply(data, origin, t1, t4, m4-m1)}


def consensus(samples):
    for a, b in itertools.combinations(sorted(samples, key=lambda s:s['uncertainty_s']), 2):
        if a['server'] != b['server'] and abs(a['offset_s']-b['offset_s']) <= .5:
            offset = (a['offset_s']+b['offset_s'])/2
            uncertainty = max(a['uncertainty_s'], b['uncertainty_s'])+abs(a['offset_s']-b['offset_s'])/2
            if uncertainty <= 1:
                return offset, uncertainty, [a, b]
    raise ValueError('Two independent time services did not agree')


class UTCClock:
    def __init__(self):
        self.anchor_us = self.anchor_mono = self.calibration = None
        self.checked_mono = None
        self.error = None
        self.last_us = 0

    def now_us(self):
        if self.anchor_us is None:
            return time.time_ns()//1000
        estimate = self.anchor_us + int((time.perf_counter()-self.anchor_mono)*1e6)
        # A small calibration correction must not reverse knowledge time.
        self.last_us = max(self.last_us, estimate)
        return self.last_us

    def install(self, samples):
        offset, uncertainty, chosen = consensus(samples)
        host, mono = time.time_ns()//1000, time.perf_counter()
        checked = host+round(offset*1e6)
        self.anchor_us, self.anchor_mono = checked, mono
        self.checked_mono, self.error = mono, None
        data = {'version': VERSION, 'checked_us': checked, 'host_us': host,
                'offset_s': offset, 'uncertainty_s': uncertainty, 'samples': chosen,
                'basis': 'Unauthenticated SNTP consensus; UTC estimate anchored to monotonic time'}
        data['id'] = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',',':')).encode()).hexdigest()
        self.calibration = data
        return data

    def status(self):
        age = time.perf_counter()-self.checked_mono if self.checked_mono is not None else None
        checked = age is not None and age <= MAX_AGE_S
        return {'version': VERSION, 'status': 'checked' if checked else 'unchecked',
                'age_s': age, 'error': self.error, 'calibration': self.calibration,
                'host_offset_s': (self.now_us()-time.time_ns()//1000)/1e6 if checked else None}


CLOCK = UTCClock()


async def check_clock():
    samples = []
    for result in await asyncio.gather(*(asyncio.to_thread(probe, s) for s in SERVERS), return_exceptions=True):
        if isinstance(result, dict):
            samples.append(result)
    try:
        return CLOCK.install(samples)
    except ValueError:
        CLOCK.error = 'UTC check failed; two agreeing time services required. Last estimate expires after 30 minutes.'
        return None


def packet_timing(received_us):
    return {'host_received_us': time.time_ns()//1000,
            'clock_id': CLOCK.calibration['id'] if CLOCK.calibration else None}
