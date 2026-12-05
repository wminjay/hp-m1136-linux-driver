# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline 100-byte settings codec and a bounded WIA request transformation.

No transport, device defaults query, scanning or control-command transmission.
All 25 wire words are big-endian; not all 25 are independent known parameters.
Unknown/packed words are retained. Use an explicit template, never fabricated
zero defaults. Even a successfully encoded block is NOT a validated device job.
"""
from dataclasses import dataclass
from collections.abc import Mapping
import struct
from .loader import uint32

SETTINGS_SIZE = 100
INT32_MAX = 0x7fffffff


def _offset(offset: int) -> int:
    if type(offset) is not int or not 0 <= offset < SETTINGS_SIZE or offset % 4:
        raise ValueError('Offset must be a DWORD boundary in the 100-byte block')
    return offset // 4


@dataclass(frozen=True)
class ScanRect:
    """Raw top/left/bottom/right, in 1/100 inch. May describe invalid extents.

    Parsing never silently sorts/clamps malformed coordinates. These values
    do not prove the physical platen size or endpoint inclusivity convention.
    """
    top: int
    left: int
    bottom: int
    right: int

    def __post_init__(self):
        for v in (self.top,self.left,self.bottom,self.right):
            uint32(v)

    @property
    def is_ordered(self) -> bool:
        return self.top <= self.bottom and self.left <= self.right


@dataclass(frozen=True)
class ScanJobSettings:
    words: tuple[int, ...]

    def __post_init__(self):
        words = tuple(self.words)
        if len(words) != 25:
            raise ValueError('Settings require exactly 25 raw words')
        for value in words:
            uint32(value)
        object.__setattr__(self,'words',words)

    @classmethod
    def from_wire(cls, data: bytes):
        if not isinstance(data,bytes):
            raise TypeError('Wire input must be immutable bytes')
        if len(data) != SETTINGS_SIZE:
            raise ValueError('Settings must contain exactly 100 bytes')
        return cls(struct.unpack('>25I',data))

    def to_wire(self) -> bytes:
        return struct.pack('>25I',*self.words)

    def word_at(self, offset: int) -> int:
        return self.words[_offset(offset)]

    def with_words(self, changes: Mapping[int,int]):
        values = list(self.words)
        for offset, value in changes.items():
            values[_offset(offset)] = uint32(value)
        return type(self)(tuple(values))

    @property
    def resolution_dpi(self) -> int:
        return self.words[3]

    @property
    def contrast_code(self) -> int:
        # HPLIP bb_start_scan takes this from current_contrast, not Y DPI.
        return self.words[2]

    @property
    def layout_code(self) -> int:
        return self.words[15]

    @property
    def source_selector_bits(self) -> int:
        return (self.words[14] >> 8) & 0xff

    @property
    def color_flag(self) -> int:
        return self.words[24]

    @property
    def requested_rect(self) -> ScanRect:
        return ScanRect(*self.words[16:20])

    @property
    def reported_rect(self) -> ScanRect:
        return ScanRect(*self.words[20:24])


@dataclass(frozen=True)
class WiaRequest:
    """Inputs to the studied x86 worker, not a public WIA COM implementation.

    Position and extent are pixels. Mode 0/2 takes layout 6, mode 3 layout 10;
    other modes preserve template layout/color. control_04 is deliberately not
    assigned a universal brightness meaning. Values are raw driver codes.
    """
    x: int
    y: int
    width: int
    height: int
    x_dpi: int
    y_dpi: int
    mode: int = 2
    contrast_code: int = 0
    control_04: int = 0
    source_selector: int = 0

    def __post_init__(self):
        for value in (self.x,self.y,self.width,self.height,self.x_dpi,self.y_dpi,
                      self.mode,self.contrast_code,self.control_04,self.source_selector):
            uint32(value)
        if not 0 < self.x_dpi <= INT32_MAX or not 0 < self.y_dpi <= INT32_MAX:
            raise ValueError('DPI must be positive signed-32-bit for the studied integer divisions')


def _axis(origin: int, extent: int, dpi: int, maximum: int) -> tuple[int,int]:
    # Native worker uses signed 32-bit multiply/divide. Only its nonnegative,
    # non-overflowing domain is reconstructed; do not emulate integer faults.
    numerator = origin * 100
    length_numerator = extent * 100 + dpi - 1
    if max(numerator,length_numerator,maximum) > INT32_MAX:
        raise ValueError('Outside studied non-overflowing x86 coordinate domain')
    start = numerator // dpi
    end = start + length_numerator // dpi
    if end > INT32_MAX:
        raise ValueError('Coordinate addition would overflow signed 32 bits')
    # Original only clips the far endpoint; it does not shift the near endpoint
    # or consult reported minimums. An inverted rectangle is preserved as such.
    return start,min(end,maximum)


def reconstruct_wia_settings(template: ScanJobSettings, request: WiaRequest) -> ScanJobSettings:
    """Pure reconstruction of observed 0x10001000 field updates, no I/O.

    Does not reproduce that worker's reset/get/set/start sequence, callbacks or
    Windows error handling. Hardware validity is a separate future policy.
    """
    bounds = template.reported_rect
    left,right = _axis(request.x,request.width,request.x_dpi,bounds.right)
    top,bottom = _axis(request.y,request.height,request.y_dpi,bounds.bottom)
    updates = {
        0x04:request.control_04 or 6,
        0x08:request.contrast_code or 6,
        0x0c:request.x_dpi,
        # Deliberately OR, not replace/clear: this is the observed Windows rule.
        0x38:template.word_at(0x38) | ((request.source_selector & 0xff) << 8),
        0x40:top,0x44:left,0x48:bottom,0x4c:right,
    }
    if request.mode in (0,2):
        updates.update({0x3c:6,0x60:0})
        if request.mode == 0:
            updates[0x08] = 6
    elif request.mode == 3:
        updates.update({0x3c:10,0x60:1})
    return template.with_words(updates)
