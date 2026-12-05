# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline big-endian ZJS numeric-item/mono framing, not a print backend.
No I/O, PJL defaults, halftoning or JBIG compression/validity claims. HPLIP
3.22.10 mono framing is an explicit profile, not Windows byte equivalence.
"""
from dataclasses import dataclass
import struct

MAGIC=b'JZJZ'
HEADER=struct.Struct('>IIIHH')
ITEM=struct.Struct('>IHBBI')
BIH=struct.Struct('>BBBBIIIBBBB')
MAX_CHUNK=1024*1024
MAX_STREAM=16*1024*1024
MAX_ITEMS=4096
MAX_CHUNKS=4096
START_DOC,END_DOC,START_PAGE,END_PAGE,JBIG_BIH,JBIG_HID,END_JBIG=range(7)

class WireFault(ValueError): pass


def integer(value,low,high):
    if type(value) is not int or not low<=value<=high: raise WireFault('Exact integer outside supported range')
    return value


def immutable(value,maximum):
    if type(value) is not bytes or len(value)>maximum: raise WireFault('Bounded immutable bytes required')
    return value


@dataclass(frozen=True)
class UIntItem:
    identifier: int
    value: int
    def __post_init__(self):
        integer(self.identifier,0,65535); integer(self.value,0,0xffffffff)
    def to_wire(self): return ITEM.pack(12,self.identifier,1,0,self.value)


@dataclass(frozen=True)
class Chunk:
    kind: int
    items: tuple
    data: bytes
    def __post_init__(self):
        integer(self.kind,0,6) # ZX type14 has a different count-field meaning.
        if type(self.items) is not tuple or len(self.items)>MAX_ITEMS or any(type(i) is not UIntItem for i in self.items):
            raise WireFault('Bounded tuple of numeric items required')
        immutable(self.data,MAX_CHUNK)
        if 16+12*len(self.items)+len(self.data)>MAX_CHUNK: raise WireFault('Chunk budget')
    def to_wire(self):
        attributes=b''.join(i.to_wire() for i in self.items)
        return HEADER.pack(16+len(attributes)+len(self.data),self.kind,len(self.items),len(attributes),0x5a5a)+attributes+self.data


def decode_chunk(raw):
    immutable(raw,MAX_CHUNK)
    if len(raw)<16: raise WireFault('Truncated chunk header')
    size,kind,count,extra,signature=HEADER.unpack_from(raw)
    if size!=len(raw) or signature!=0x5a5a: raise WireFault('Chunk length/signature mismatch')
    if count>MAX_ITEMS or extra!=12*count or 16+extra>size: raise WireFault('Numeric item count/extent mismatch')
    items=[]
    for offset in range(16,16+extra,12):
        length,identifier,tag,reserved,value=ITEM.unpack_from(raw,offset)
        if length!=12 or tag!=1 or reserved!=0: raise WireFault('Unsupported item encoding; no coercion')
        items.append(UIntItem(identifier,value))
    return Chunk(kind,tuple(items),raw[16+extra:])


def encode_stream(chunks):
    if type(chunks) is not tuple or not 1<=len(chunks)<=MAX_CHUNKS or any(type(c) is not Chunk for c in chunks):
        raise WireFault('Bounded nonempty chunk tuple required')
    if 4+sum(16+12*len(c.items)+len(c.data) for c in chunks)>MAX_STREAM: raise WireFault('Stream budget')
    return MAGIC+b''.join(c.to_wire() for c in chunks)


def decode_stream(raw):
    immutable(raw,MAX_STREAM)
    if not raw.startswith(MAGIC): raise WireFault('Explicit big-endian JZJZ stream required; PJL not parsed')
    offset=4; chunks=[]
    while offset<len(raw):
        if len(chunks)>=MAX_CHUNKS or len(raw)-offset<16: raise WireFault('Chunk count/truncated stream')
        size=struct.unpack_from('>I',raw,offset)[0]
        if not 16<=size<=MAX_CHUNK or size>len(raw)-offset: raise WireFault('Invalid chunk extent')
        chunks.append(decode_chunk(raw[offset:offset+size])); offset+=size
    if not chunks: raise WireFault('Empty stream')
    return tuple(chunks) # Structural only: not a complete job or JBIG validation.


@dataclass(frozen=True)
class MonoPage:
    width: int
    height: int
    resolution_x: int
    resolution_y: int
    paper: int
    source: int
    media: int
    toner_save: int
    def __post_init__(self):
        for name in ('width','height','resolution_x','resolution_y'): integer(getattr(self,name),1,65535)
        for name in ('paper','source','media'): integer(getattr(self,name),0,0xffffffff)
        integer(self.toner_save,0,1)
    @property
    def raster_width(self): return (self.width+31)//32*32
    def start_chunk(self):
        # HPLIP mono simplex StartPage: one plane, one bit, one device copy,
        # RET_ON. This does not implement job-level copies or software duplex.
        pairs=((4,1),(6,self.media),(3,self.paper),(5,self.source),(7,1),
               (8,self.resolution_x),(9,self.resolution_y),(12,self.raster_width),(13,self.height),
               (16,1),(17,self.raster_width),(18,self.height),(22,1),(23,self.toner_save))
        return Chunk(START_PAGE,tuple(UIntItem(k,v) for k,v in pairs),b'')


@dataclass(frozen=True)
class JbigFraming:
    bih: bytes
    body: bytes
    def __post_init__(self):
        immutable(self.bih,20); immutable(self.body,MAX_STREAM-4096)
        if len(self.bih)!=20: raise WireFault('Exact 20-byte BIH required')
    @property
    def padding(self): return (-len(self.body))%16
    def chunks(self):
        result=[Chunk(JBIG_BIH,(),self.bih)]
        full=len(self.body)//65536
        result.extend(Chunk(JBIG_HID,(),self.body[i*65536:(i+1)*65536]) for i in range(full))
        # Upstream mono emits this last chunk even for exact multiples of 64KiB.
        result.append(Chunk(JBIG_HID,(),self.body[full*65536:]+b'\0'*self.padding))
        result.append(Chunk(END_JBIG,(),b''))
        return tuple(result)


def mono_fragment(page,jbig):
    """ZJS document framing only; caller must supply genuinely encoded JBIG.

    Checks single-plane dimensions, not compression correctness, pixel polarity,
    physical margins, printable region, JBIG options or device acceptance.
    """
    if type(page) is not MonoPage or type(jbig) is not JbigFraming: raise WireFault('Explicit mono page and framing required')
    dl,d,planes,reserved,width,height,l0,mx,my,order,options=BIH.unpack(jbig.bih)
    if (dl,d,planes,reserved,width,height)!=(0,0,1,0,page.raster_width,page.height):
        raise WireFault('Single-layer single-plane BIH dimensions must match page')
    start=Chunk(START_DOC,(UIntItem(1,0),UIntItem(0,0),UIntItem(2,1)),b'')
    return encode_stream((start,page.start_chunk())+jbig.chunks()+(Chunk(END_PAGE,(),b''),Chunk(END_DOC,(),b'')))


def pack_mono_bits(rows,width):
    """Pack supplied 0/1 bit samples MSB-first; zero-pad to a 32-bit stride.

    This is not grayscale thresholding or a claim about device black polarity.
    Only off-image stride bits are zeroed; no absent rows/pixels are fabricated.
    """
    integer(width,1,65535)
    if type(rows) is not tuple or not 1<=len(rows)<=65535: raise WireFault('Explicit nonempty row tuple required')
    stride=(width+31)//32*4
    if stride*len(rows)>MAX_STREAM or width*len(rows)>MAX_STREAM: raise WireFault('Bitmap budget')
    for row in rows:
        immutable(row,width)
        if len(row)!=width or any(bit not in (0,1) for bit in row): raise WireFault('Exact rows of binary samples required')
    out=bytearray(stride*len(rows))
    for y,row in enumerate(rows):
        for x,bit in enumerate(row): out[y*stride+x//8]|=bit<<(7-x%8)
    return bytes(out)
