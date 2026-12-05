# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded offline scanner-channel framing and opaque image block decoding.

No USB, network, DLL loading, reset, retries, scanning or image reconstruction.
Framing completeness does not prove a job completed or image content is valid.
Unknown words/operations/status values and all image bytes remain untouched.
"""
from dataclasses import dataclass
import struct
from .loader import uint32
from .scanner_settings import ScanJobSettings

MAGIC = 0x41535001
HEADER_SIZE = 32
IMAGE_HEADER_SIZE = 24
MAX_PAYLOAD = 16 * 1024 * 1024  # Diagnostic policy, NOT a discovered device limit.
MAX_FEED = 64 * 1024


def _words(values, count):
    result = tuple(values)
    if len(result) != count:
        raise ValueError(f'Expected {count} words')
    for value in result:
        uint32(value)
    return result


def _bytes(value):
    if not isinstance(value,bytes):
        raise TypeError('Wire input must be immutable bytes')
    return value


def _limit(value):
    if type(value) is not int or not 0 <= value <= MAX_PAYLOAD:
        raise ValueError('Payload policy must be 0..16 MiB')
    return value


@dataclass(frozen=True)
class WireHeader:
    words: tuple[int, ...]

    def __post_init__(self):
        object.__setattr__(self,'words',_words(self.words,8))
        if self.words[0] != MAGIC:
            raise ValueError('Invalid ASP signature or byte order')

    @classmethod
    def from_wire(cls, data: bytes):
        if len(_bytes(data)) != HEADER_SIZE:
            raise ValueError('Expected exactly 32 header bytes')
        return cls(struct.unpack('>8I',data))

    def to_wire(self):
        return struct.pack('>8I',*self.words)

    @property
    def operation(self):
        return self.words[1]

    @property
    def status(self):
        return self.words[4]

    @property
    def payload_length(self):
        return self.words[5]


@dataclass(frozen=True)
class ImageDataHeader:
    words: tuple[int, ...]

    def __post_init__(self):
        object.__setattr__(self,'words',_words(self.words,6))

    @classmethod
    def from_wire(cls, data: bytes):
        if len(_bytes(data)) != IMAGE_HEADER_SIZE:
            raise ValueError('Expected exactly 24 image subheader bytes')
        return cls(struct.unpack('>6I',data))

    def to_wire(self):
        return struct.pack('>6I',*self.words)

    @property
    def format_code(self):
        return self.words[0]

    @property
    def width_pixels(self):
        # bb_get_parameters copies this to SANE pixels_per_line after starting.
        return self.words[4]

    def observed_plane_stride(self, maximum=MAX_PAYLOAD):
        """Product used by plugin line consumers; not a universal format spec.

        The independent meanings of offset 0x0c and 0x14 remain unassigned.
        No claim that every format is 8-bit, uncompressed or row-aligned.
        """
        _limit(maximum)
        stride = self.words[3] * self.words[5]
        if stride > maximum:
            raise ValueError('Derived stride exceeds diagnostic policy')
        return stride


@dataclass(frozen=True)
class ImageBlock:
    header: ImageDataHeader
    data: bytes

    def __post_init__(self):
        if not isinstance(self.header,ImageDataHeader):
            raise TypeError('Expected ImageDataHeader')
        _bytes(self.data)

    @classmethod
    def from_payload(cls, payload: bytes):
        if len(_bytes(payload)) < IMAGE_HEADER_SIZE:
            raise ValueError('Image payload is shorter than its 24-byte subheader')
        if len(payload) > MAX_PAYLOAD:
            raise ValueError('Image payload exceeds diagnostic policy')
        return cls(ImageDataHeader.from_wire(payload[:IMAGE_HEADER_SIZE]),payload[IMAGE_HEADER_SIZE:])

    def to_payload(self):
        return self.header.to_wire()+self.data


@dataclass(frozen=True)
class Frame:
    header: WireHeader
    payload: bytes

    def __post_init__(self):
        if not isinstance(self.header,WireHeader):
            raise TypeError('Expected WireHeader')
        if len(_bytes(self.payload)) != self.header.payload_length:
            raise ValueError('Payload size does not match header')

    def to_wire(self):
        return self.header.to_wire()+self.payload

    @classmethod
    def from_wire(cls, data: bytes, max_payload=MAX_PAYLOAD):
        _bytes(data); _limit(max_payload)
        if len(data) < HEADER_SIZE:
            raise ValueError('Truncated frame header')
        header = WireHeader.from_wire(data[:HEADER_SIZE])
        if header.payload_length > max_payload:
            raise ValueError('Payload declaration exceeds diagnostic policy')
        if len(data) != HEADER_SIZE+header.payload_length:
            raise ValueError('Frame is truncated or contains trailing bytes')
        return cls(header,data[HEADER_SIZE:])

    def settings(self):
        # op7 request carries settings; its acknowledgement usually does not.
        if self.header.operation not in (6,7,9):
            raise ValueError('Not a known settings-carrying operation')
        return ScanJobSettings.from_wire(self.payload)

    def image(self):
        if self.header.operation != 5:
            raise ValueError('Not an image-data operation')
        return ImageBlock.from_payload(self.payload)


class FrameDecodeError(ValueError):
    def __init__(self, message, completed_frames=()):
        super().__init__(message)
        self.completed_frames = tuple(completed_frames)


class FrameDecoder:
    """Incremental framing for already-demultiplexed scanner-channel bytes.

    Feed at most 64 KiB per call. Pending storage is bounded by the declared
    payload policy + one feed + header, not by an entire scan. Caller owns
    returned frames. Bad wire input permanently poisons this decoder; no magic
    resynchronization, retries, implied EOF or automatic reset is attempted.
    Any frames completed before an error in that feed are attached to the
    exception; malformed pending bytes remain available for diagnostics.
    """
    def __init__(self, max_payload=MAX_PAYLOAD):
        self.max_payload = _limit(max_payload)
        self._buffer = bytearray()
        self._failed = False
        self._closed = False

    @property
    def pending_bytes(self):
        return bytes(self._buffer)

    def _ready(self):
        if self._failed:
            raise RuntimeError('Decoder failed; create a new instance for a new stream')
        if self._closed:
            raise RuntimeError('Decoder has reached EOF')

    def _fail(self, message, completed=(), consumed=0):
        del self._buffer[:consumed]
        self._failed = True
        raise FrameDecodeError(message,completed)

    def feed(self, chunk: bytes):
        self._ready(); _bytes(chunk)
        if len(chunk) > MAX_FEED:
            raise ValueError('Split input into chunks no larger than 64 KiB')
        self._buffer.extend(chunk)
        offset = 0
        frames = []
        while len(self._buffer)-offset >= HEADER_SIZE:
            try:
                header = WireHeader.from_wire(bytes(self._buffer[offset:offset+HEADER_SIZE]))
            except ValueError as exc:
                self._fail(str(exc),frames,offset)
            if header.payload_length > self.max_payload:
                self._fail('Payload declaration exceeds diagnostic policy',frames,offset)
            end = offset+HEADER_SIZE+header.payload_length
            if len(self._buffer) < end:
                break
            frames.append(Frame(header,bytes(self._buffer[offset+HEADER_SIZE:end])))
            offset = end
        del self._buffer[:offset]
        return frames

    def finish(self):
        self._ready()
        if self._buffer:
            self._fail(f'Truncated frame at EOF: {len(self._buffer)} pending bytes')
        self._closed = True
