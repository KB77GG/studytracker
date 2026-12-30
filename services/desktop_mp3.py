"""Bounded, lossless MP3-in-MP4 for desktop practice. No decoder or file access."""

from array import array
from dataclasses import dataclass
from functools import lru_cache
from struct import pack
from sys import byteorder

MAX_BYTES = 48 * 1024 * 1024
MAX_FRAMES = 100_000
PERIOD = 30
# Layer III synthesis latency used with the LAME gapless fields.
DECODER_DELAY = 529
LOW_BITRATES = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)
BITRATES = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)


@dataclass(frozen=True)
class Frame:
    rate: int
    channels: int
    bitrate: int
    size: int

    @property
    def samples(self):
        return 1152 if self.rate >= 32000 else 576

    @property
    def xing_offset(self):
        if self.rate >= 32000:
            return 21 if self.channels == 1 else 36
        return 13 if self.channels == 1 else 21


def _number(data):
    return int.from_bytes(data, "big")


def _bounds(data):
    start, end = 0, len(data)
    if data[:3] == b"ID3":
        if end < 10 or data[3] not in (2, 3, 4) or any(b & 128 for b in data[6:10]):
            raise ValueError("invalid ID3 header")
        for digit in data[6:10]:
            start = start * 128 + digit
        start += 10
        if data[3] == 4 and data[5] & 16:
            if data[start : start + 3] != b"3DI":
                raise ValueError("invalid ID3 footer")
            start += 10
    if end >= 128 and data[end - 128 : end - 125] == b"TAG":
        end -= 128
    if start + 4 > end:
        raise ValueError("no audio")
    return start, end


def _frame(data, pos, end):
    if pos + 4 > end or data[pos] != 255 or data[pos + 1] & 0xFE not in (0xFA, 0xF2):
        raise ValueError("expected MPEG-1 or MPEG-2 Layer III")
    frame = _profile(data[pos + 1] & 0xFE == 0xF2, data[pos + 2], data[pos + 3] >> 6 == 3)
    if pos + frame.size > end:
        raise ValueError("truncated frame")
    return frame


@lru_cache(maxsize=128)
def _profile(low, flags, mono):
    rate = (44100, 48000, 32000, 0)[(flags >> 2) & 3]
    bitrate = BITRATES[flags >> 4]
    if low:
        rate //= 2
        bitrate = LOW_BITRATES[flags >> 4]
    if not rate or not bitrate:
        raise ValueError("reserved rate")
    size = (72000 if low else 144000) * bitrate // rate + ((flags >> 1) & 1)
    return Frame(rate, 1 if mono else 2, bitrate, size)


def _tag_crc(header):
    # CRC-16/ARC. Some Lavc mono tags include zero padding to the stereo offset.
    crc = 0
    for byte in header:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


def _trims(header, frame, count, length):
    offset = frame.xing_offset
    tag = header[offset:]
    if len(tag) < 8 or _number(tag[4:8]) != 15:
        return None
    if len(tag) < 120 or _number(tag[8:12]) != count or _number(tag[12:16]) != length:
        raise ValueError("inconsistent Xing index")
    if len(tag) < 156 or tag[120:124] not in (b"LAME", b"Lavc", b"Lavf"):
        return None
    prefix = header[: offset + 154]
    if _number(tag[154:156]) not in (_tag_crc(prefix), _tag_crc(prefix.ljust(190, b"\0"))):
        raise ValueError("invalid gapless metadata")
    delay_padding = _number(tag[141:144])
    lead, tail = delay_padding >> 12, delay_padding & 4095
    if lead > 3000 or not DECODER_DELAY <= tail <= 3000 or lead + tail >= count * frame.samples:
        raise ValueError("invalid gapless length")
    return lead + DECODER_DELAY, tail - DECODER_DELAY


@dataclass(frozen=True)
class Layout:
    mode: str
    start: int
    end: int
    prefixes: tuple[bytes, ...] = (b"",)


def layout(data):
    """Read only frame headers and side information, never retain source bytes."""
    original = Layout("original-unindexed", 0, len(data))
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("MP3 size limit")
    start, end = _bounds(data)
    if data[start] == 255 and data[start + 1] & 0xFE == 0xE2:
        # MPEG-2.5 has no corresponding MPEG-1/2 Audio object type here.
        if end - start < 24:
            raise ValueError("short MPEG-2.5 frame")
        return original
    first = _frame(data, start, end)
    header = data[start : start + first.size]
    offset = first.xing_offset
    if header[36:40] == b"VBRI" or not header[1] & 1:
        return original
    tagged = header[offset : offset + 4] in (b"Xing", b"Info")
    audio = pos = start + first.size if tagged else start
    rates, sizes = set(), array("I")
    payload = 0
    reservoir_ok = True
    # Parse headers directly from a bounded block. Reload before a header or
    # reservoir pointer straddles its edge. Size validation uses the track end.
    base, block = 0, b""
    while pos < end:
        if pos + 6 > base + len(block):
            base, block = pos, data[pos : min(pos + 65536, end)]
        at = pos - base
        frame = _frame(block, at, end - base)
        if len(sizes) >= MAX_FRAMES:
            return original
        if frame.rate != first.rate or frame.channels != first.channels:
            raise ValueError("inconsistent frames")
        if not block[at + 1] & 1:
            return original  # Protected frames have extra CRC fields.
        # Verify that a jump can rebuild the bit reservoir. In MPEG-2 the
        # smallest stereo frame has just 24 - 21 = 3 usable bytes. Even there,
        # 85 frames cover the full 255-byte pointer in 2.04 s. MPEG-1 needs
        # at most 511 bytes at >=60 bytes/frame. The player leaves >=3 s,
        # including IMDCT overlap and synthesis history, before audible output.
        if payload < 511:
            back = block[at + 4]
            if first.samples == 1152:
                back = 2 * back + (block[at + 5] >> 7)
            reservoir_ok &= back <= payload
            payload += frame.size - offset
        rates.add(frame.bitrate)
        sizes.append(frame.size)
        pos += frame.size
    if not sizes:
        raise ValueError("empty track")
    if len(rates) == 1:
        return Layout("original-cbr", 0, len(data))
    # An excerpt starting inside an existing reservoir cannot be pre-rolled.
    if data[audio + 4] or (first.samples == 1152 and data[audio + 5] & 128):
        return original
    trims = _trims(header, first, len(sizes), end - start) if tagged else (0, 0)
    if trims is None:
        return original
    if byteorder == "little":
        sizes.byteswap()
    phases = [0]
    if reservoir_ok and len(sizes) * first.samples - sum(trims) > PERIOD * first.rate:
        phases.extend((PERIOD // 2, PERIOD))
    prefixes = tuple(_prefix(first, sizes, end - audio, *trims, phase) for phase in phases)
    return Layout("indexed-mp4", audio, end, prefixes)


def representation(data):
    """In-memory reference for callers with bytes. HTTP always streams layout()."""
    plan = layout(data)
    return plan.prefixes[0] + data[plan.start : plan.end], plan.mode


def _ints(*values):
    return pack(f">{len(values)}I", *values)


def _box(name, *parts):
    return _ints(8 + sum(map(len, parts))) + name + b"".join(parts)


def _full(name, *parts, flags=0):
    return _box(name, _ints(flags), *parts)


def _description(frame):
    # ISO/IEC 14496-1 ES_Descriptor, MPEG-1/2 Audio (0x6b/0x69), AudioStream (0x05).
    audio_type, peak = (0x6B, 320000) if frame.rate >= 32000 else (0x69, 160000)
    decoder = bytes((4, 13, audio_type, 0x15)) + bytes(3) + _ints(peak, 0)
    es = b"\x03\x15\x00\x01\x00" + decoder + b"\x06\x01\x02"
    sample = pack(">6xH8xHH4xI", 1, frame.channels, 16, frame.rate << 16)
    return _full(b"stsd", _ints(1), _box(b"mp4a", sample, _full(b"esds", es)))


def _prefix(frame, sizes, length, lead, tail, phase):
    # Keep time in samples. The edit removes initial encoder + synthesis latency.
    # Skip only entire padding samples outside the playable end, retaining mdat verbatim.
    whole, remainder = divmod(tail, frame.samples)
    count = len(sizes) - whole
    media = count * frame.samples - remainder
    duration = media - lead
    clock = _ints(0, 0, frame.rate)
    matrix = _ints(65536, 0, 0, 0, 65536, 0, 0, 0, 1 << 30)
    unity = _ints(65536, 1 << 24)
    mvhd = _full(b"mvhd", clock, _ints(duration), unity, bytes(8), matrix, bytes(24), _ints(2))
    tkhd = _full(b"tkhd", _ints(0, 0, 1, 0, duration, 0, 0, 0, 1 << 24), matrix, bytes(8), flags=3)
    edit = _box(b"edts", _full(b"elst", _ints(1, duration, lead, 65536)))
    mdhd = _full(b"mdhd", clock, _ints(media, 0x55C40000))
    handler = _full(b"hdlr", bytes(4), b"soun", bytes(13))
    dinf = _box(b"dinf", _full(b"dref", _ints(1), _full(b"url ", flags=1)))
    times = _ints(1, count, frame.samples)
    if remainder:
        times = _ints(2, count - 1, frame.samples, 1, frame.samples - remainder)
        if count == 1:
            times = _ints(1, 1, media)
    # The canonical representation has only the truly independent first point.
    # Two private player variants add decoder entry points, NOT audible starts.
    # Round down on the original sample clock. Never accumulate frame rounding.
    sync = [1]
    if phase:
        for second in range(phase, duration // frame.rate, PERIOD):
            sync.append(1 + (second * frame.rate + lead) // frame.samples)
    tables = (
        _description(frame),
        _full(b"stts", times),
        _full(b"stss", _ints(len(sync), *sync)),
        _full(b"stsc", _ints(1, 1, count, 1)),
        _full(b"stsz", _ints(0, count), sizes[:count].tobytes()),
    )

    def movie(offset):
        table = _box(b"stbl", *tables, _full(b"stco", _ints(1, offset)))
        info = _box(b"minf", _full(b"smhd", bytes(4)), dinf, table)
        track = _box(b"trak", tkhd, edit, _box(b"mdia", mdhd, handler, info))
        return _box(b"moov", mvhd, track)

    ftyp = _box(b"ftyp", b"isom", _ints(512), b"isomiso2mp41")
    offset = len(ftyp) + len(movie(0)) + 8
    return ftyp + movie(offset) + _ints(length + 8) + b"mdat"
