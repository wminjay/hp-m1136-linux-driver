# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline, single-threaded, bounded 8-bit flatbed row reconstruction.

Explicit profiles only: format 6 gray, 3/4/5 separate RGB streams, and format
10 B/R/G planes within each row. These are static consumer-derived profiles,
NOT hardware-validated capabilities. Unknown subheader words are not row IDs.
No USB, scan transactions, compression, gamma, thresholding or image files.

Unlike some native paths, incomplete rows never read stale bytes or get padded.
All input bytes are accounted for as pixels or retained source-row padding.
Caller must retain original frames to preserve headers and packet arrival order.
"""
from dataclasses import dataclass
from enum import Enum
from .scanner_wire import Frame, ImageBlock, ImageDataHeader

MAX_STRIDE = 64 * 1024
MAX_PENDING = 16 * 1024 * 1024
DEFAULT_PENDING = 4 * 1024 * 1024
MAX_ROWS = 1_000_000  # Implementation policies, not discovered hardware limits.


class Layout(str, Enum):
    GRAY8 = 'gray8'
    RGB8_PLANAR = 'rgb8-planar'
    BRG8_LINES = 'brg8-lines'


def _integer(value, minimum, maximum, name):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f'{name} must be an integer in {minimum}..{maximum}')
    return value


@dataclass(frozen=True)
class RowSpec:
    layout: Layout
    width: int
    stride: int

    def __post_init__(self):
        object.__setattr__(self,'layout',Layout(self.layout))
        _integer(self.width,1,MAX_STRIDE,'width')
        _integer(self.stride,self.width,MAX_STRIDE,'stride')

    @property
    def formats(self):
        if self.layout == Layout.GRAY8:
            return (6,)
        if self.layout == Layout.RGB8_PLANAR:
            return (3,4,5)
        return (10,)

    @property
    def components(self):
        return 1 if self.layout == Layout.GRAY8 else 3

    @property
    def source_bytes_per_row(self):
        return self.stride*self.components

    @property
    def bytes_per_stream_row(self):
        return self.stride*(3 if self.layout == Layout.BRG8_LINES else 1)


@dataclass(frozen=True)
class SourceRow:
    format_code: int
    data: bytes  # Full consumed span, including non-pixel suffixes.


@dataclass(frozen=True)
class DecodedRow:
    index: int
    spec: RowSpec
    pixels: bytes  # Gray8, or RGBRGB...; NOT a Windows DIB buffer.
    sources: tuple[SourceRow, ...]
    padding: tuple[bytes, ...]  # Gray; R/G/B; or B/R/G according to profile.


@dataclass(frozen=True)
class RowSummary:
    rows: int
    input_bytes: int
    pixel_bytes: int
    padding_bytes: int
    expected_rows: int | None
    # This summary never implies EndPage, EndJob, or physical scan success.


class RowDataError(ValueError):
    """Terminal stream error. Caller still owns the rejected frame/chunk."""
    def __init__(self,message,pending_counts):
        super().__init__(message)
        self.pending_counts = dict(pending_counts)


class BufferFull(BufferError):
    """Recoverable capacity rejection: no bytes from this push were accepted.

    Drain rows and retry, or split the caller-retained chunk. Never discard an
    earlier channel to make space. If no complete row exists, the caller needs
    a different delivery/spooling plan or larger explicitly bounded capacity.
    """


class DrainRequired(RuntimeError):
    """Complete rows remain: pop them before finishing; nothing was discarded."""


class _ByteQueue:
    def __init__(self):
        self.data = bytearray()
        self.head = 0

    def __len__(self):
        return len(self.data)-self.head

    def append(self,data):
        if self.head:
            del self.data[:self.head]
            self.head = 0
        self.data.extend(data)

    def peek(self,size):
        return bytes(memoryview(self.data)[self.head:self.head+size])

    def consume(self,size):
        self.head += size
        if self.head == len(self.data):
            self.data.clear()
            self.head = 0
        elif self.head >= MAX_STRIDE and self.head*2 >= len(self.data):
            del self.data[:self.head]
            self.head = 0


class RowAssembler:
    """Push bounded chunks, pull one complete row at a time, finish explicitly.

    FIFO within each source channel, fixed geometry, no page/sheet mixing.
    Capacity bounds unconsumed bytes, not total process RSS or caller-held rows.
    Retained consumed prefixes are periodically compacted. No automatic resets.
    Only stride factor 1 is accepted; other values need separate validation.
    """
    def __init__(self,spec: RowSpec,*,max_pending=DEFAULT_PENDING,max_rows=MAX_ROWS):
        if not isinstance(spec,RowSpec):
            raise TypeError('Expected RowSpec')
        self._spec = spec
        self._capacity = _integer(max_pending,spec.source_bytes_per_row,MAX_PENDING,'max_pending')
        self._max_rows = _integer(max_rows,1,MAX_ROWS,'max_rows')
        self._queues = {code:_ByteQueue() for code in spec.formats}
        self._rows = 0
        self._input_bytes = 0
        self._closed = False
        self._failed = False

    @property
    def spec(self):
        return self._spec

    @property
    def rows_emitted(self):
        return self._rows

    @property
    def pending_counts(self):
        return {code:len(queue) for code,queue in self._queues.items()}

    @property
    def pending_source(self):
        """Copy of unconsumed source bytes, also available after failure."""
        return {code:queue.peek(len(queue)) for code,queue in self._queues.items()}

    def _ready(self):
        if self._failed:
            raise RuntimeError('Row stream failed; retained bytes are diagnostic only')
        if self._closed:
            raise RuntimeError('Row stream is already finished')

    def _fail(self,message):
        self._failed = True
        raise RowDataError(message,self.pending_counts)

    def push(self,header: ImageDataHeader,chunk: bytes):
        """Supply all/part of a validated image payload, not a new wire packet.

        The full original frame/status/length must be validated upstream when
        using this low-level chunk API. words[1:3] are deliberately uninterpreted.
        API type/capacity errors do not mutate the stream; format/geometry errors
        poison it. Rejected chunks are not copied: the caller retains them.
        """
        self._ready()
        if not isinstance(header,ImageDataHeader) or not isinstance(chunk,bytes):
            raise TypeError('Expected ImageDataHeader and immutable bytes')
        if header.format_code not in self._queues:
            self._fail('Unsupported format for the selected flatbed 8-bit profile')
        if header.words[3] != 1:
            self._fail('Only explicit stride-factor-1 profiles are implemented')
        if header.width_pixels != self.spec.width or header.words[5] != self.spec.stride:
            self._fail('Image geometry changed or does not match the explicit profile')
        if sum(self.pending_counts.values())+len(chunk) > self._capacity:
            raise BufferFull('Pending-source budget exceeded; chunk was not accepted')
        if chunk:
            self._queues[header.format_code].append(chunk)
            self._input_bytes += len(chunk)

    def push_block(self,block: ImageBlock):
        self._ready()
        if not isinstance(block,ImageBlock):
            raise TypeError('Expected ImageBlock from a validated frame')
        self.push(block.header,block.data)

    def push_frame(self,frame: Frame):
        self._ready()
        if not isinstance(frame,Frame):
            raise TypeError('Expected Frame')
        if frame.header.operation != 5 or frame.header.status != 0:
            self._fail('Expected a successful image-data frame, not a control/error event')
        try:
            block = frame.image()
        except ValueError as exc:
            self._fail(str(exc))
        self.push_block(block)

    def _row_available(self):
        size = self.spec.bytes_per_stream_row
        return all(len(queue) >= size for queue in self._queues.values())

    def pop_row(self):
        self._ready()
        if not self._row_available():
            return None
        if self._rows >= self._max_rows:
            self._fail('Configured maximum row count exceeded; extra source bytes retained')
        spec = self.spec
        size = spec.bytes_per_stream_row
        sources = tuple(SourceRow(code,self._queues[code].peek(size)) for code in spec.formats)
        if spec.layout == Layout.BRG8_LINES:
            raw = sources[0].data
            planes = tuple(raw[n*spec.stride:(n+1)*spec.stride] for n in range(3))
        else:
            planes = tuple(source.data for source in sources)
        padding = tuple(plane[spec.width:] for plane in planes)
        if spec.layout == Layout.GRAY8:
            pixels = planes[0][:spec.width]
        else:
            order = (1,2,0) if spec.layout == Layout.BRG8_LINES else (0,1,2)
            interleaved = bytearray(spec.width*3)
            for component,plane in enumerate(order):
                interleaved[component::3] = planes[plane][:spec.width]
            pixels = bytes(interleaved)
        row = DecodedRow(self._rows,spec,pixels,sources,padding)
        for queue in self._queues.values():
            queue.consume(size)
        self._rows += 1
        return row

    def finish(self,*,expected_rows=None):
        """Verify supplied-source alignment, optionally exact caller-known height.

        No automatic image trimming, padding, EndPage inference or cancellation.
        Extra whole rows must be pulled and reported, never mistaken for padding.
        """
        self._ready()
        if expected_rows is not None:
            _integer(expected_rows,0,self._max_rows,'expected_rows')
        if self._row_available():
            raise DrainRequired('Complete rows remain; drain before finish')
        if any(self.pending_counts.values()):
            self._fail('Truncated row or unmatched color-plane data at source EOF')
        if expected_rows is not None and expected_rows != self._rows:
            self._fail(f'Row count mismatch: expected {expected_rows}, emitted {self._rows}')
        pixel_bytes = self._rows*self.spec.width*self.spec.components
        self._closed = True
        return RowSummary(self._rows,self._input_bytes,pixel_bytes,
                          self._input_bytes-pixel_bytes,expected_rows)
