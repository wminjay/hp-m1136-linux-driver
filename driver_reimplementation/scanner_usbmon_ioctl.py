"""Offline wire layouts for the explicitly selected asm-generic ioctl encoding.
No fcntl, pointers dereferenced, host-layout inference, ioctl, or device access.
32/64 describe the CALLER word size, not merely the producing kernel's size.
"""
from dataclasses import dataclass
import struct
from .scanner_usbmon import integer


@dataclass(frozen=True)
class IoctlLayout:
    caller_bits: int
    byteorder: str
    encoding: str

    def __post_init__(self):
        if type(self.caller_bits) is not int or self.caller_bits not in (32,64): raise ValueError('Explicit caller word size required')
        if self.byteorder not in ('little','big') or self.encoding!='asm-generic-14bit': raise ValueError('Unsupported explicit ioctl profile')

    @property
    def order(self): return '<' if self.byteorder=='little' else '>'
    @property
    def get(self): return struct.Struct(self.order+('III' if self.caller_bits==32 else 'QQQ'))
    @property
    def mfetch(self): return struct.Struct(self.order+('III' if self.caller_bits==32 else 'QII'))
    @property
    def commands(self):
        # _IOC(dir, 0x92, nr, size): generic 8/8/14/2 bit positions.
        return {'getx':(1<<30)|(self.get.size<<16)|0x920a,
                'mfetch':(3<<30)|(self.mfetch.size<<16)|0x9207,
                'mflush':0x9208,'stats':(2<<30)|(8<<16)|0x9203,'ring_size':0x9205}

    def pointer(self,value): integer(value,1,(1<<self.caller_bits)-1); return value

    def pack_fetch(self,vector,maximum):
        self.pointer(vector); integer(maximum,1,256)
        # Never combine fetch and flush: a failed MFETCH may already have flushed.
        return self.mfetch.pack(vector,maximum,0)

    def unpack_fetch(self,data,*,vector,maximum):
        self.pointer(vector); integer(maximum,1,256)
        if type(data) is not bytes or len(data)!=self.mfetch.size: raise ValueError('Exact output struct required')
        p,n,f=self.mfetch.unpack(data)
        if p!=vector or f!=0 or not 1<=n<=maximum: raise ValueError('Changed pointer/flush or invalid fetch count; not EOF')
        return n

    def unpack_offsets(self,data,count):
        integer(count,1,256)
        if type(data) is not bytes or len(data)!=4*count: raise ValueError('Exact uint32 offset vector required')
        return struct.unpack(self.order+'I'*count,data)

    def pack_getx(self,header,data,capacity):
        self.pointer(header); integer(capacity,0,0x10000000)
        integer(data,0 if capacity==0 else 1,(1<<self.caller_bits)-1)
        # Codec only. GETX with capacity zero consumes the WHOLE record; it is
        # NOT a header peek and cannot implement select-then-fetch-payload.
        return self.get.pack(header,data,capacity)
