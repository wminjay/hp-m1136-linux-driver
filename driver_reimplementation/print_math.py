# SPDX-License-Identifier: GPL-2.0-or-later
"""Owned binary64 power/gamma library binding; no printer or document I/O."""
import ctypes
from dataclasses import dataclass
from pathlib import Path
import struct

class _Result(ctypes.Structure):
    _fields_=[('bits',ctypes.c_uint64),('range',ctypes.c_uint32),('integer',ctypes.c_uint32)]

@dataclass(frozen=True)
class PowerResult:
    bits: int
    range: int
    integer: int
    @property
    def value(self):return struct.unpack('<d',struct.pack('<Q',self.bits))[0]

class NativePrintMath:
    """Load an explicitly selected trusted build of the project math library.

    The library remains owned by this object. Gamma returns an immutable copy;
    no ctypes buffer or DLL pointer escapes to the raster renderer. This is a
    binary64 API, not the original ST0 calling convention or FPU exception ABI.
    """
    def __init__(self,path):
        path=Path(path)
        if not path.is_absolute() or not path.is_file():raise ValueError('Absolute existing trusted math-library path required')
        loader=ctypes.WinDLL if hasattr(ctypes,'WinDLL') else ctypes.CDLL
        self._library=loader(str(path))
        self._power=self._library.npm_power
        self._power.argtypes=[ctypes.c_uint64,ctypes.c_uint64,ctypes.POINTER(_Result)];self._power.restype=ctypes.c_int
        self._gamma=self._library.npm_gamma
        self._gamma.argtypes=[ctypes.POINTER(ctypes.c_uint32),ctypes.c_uint32,ctypes.c_uint32];self._gamma.restype=ctypes.c_int
    def power_bits(self,x,y):
        for value in (x,y):
            if type(value) is not int or not 0<=value<1<<64:raise ValueError('Unsigned binary64 bit pattern required')
        result=_Result()
        if self._power(x,y,ctypes.byref(result))!=1:raise RuntimeError('Native power rejected the result buffer')
        return PowerResult(result.bits,result.range,result.integer)
    def power(self,x,y):
        if type(x) is not float or type(y) is not float:raise TypeError('Explicit binary64 float arguments required')
        return self.power_bits(struct.unpack('<Q',struct.pack('<d',x))[0],struct.unpack('<Q',struct.pack('<d',y))[0])
    def gamma8(self,gamma):
        if type(gamma) is not int or not 0<=gamma<1<<32:raise ValueError('Unsigned gamma in thousandths required')
        table=(ctypes.c_uint32*256)(*range(256))
        if self._gamma(table,256,gamma) not in (1,2):raise RuntimeError('Native gamma rejected its owned identity table')
        if any(v>255 for v in table):raise RuntimeError('Native gamma returned an invalid Gray8 mapping')
        return bytes(int(value) for value in table)
