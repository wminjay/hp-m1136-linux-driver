# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline bounded mono/simplex job assembly; no transport or job submission.

PJL/document sequence follows HPLIP 3.22.10 LJZjStream with job attributes
PJL disabled (its actual inherited default), one device copy per page.
Does not execute that filter, HP plugins or DLLs. The ESC E prefix is the
public path's PCL reset command, NOT a USB reset and NOT sent by this module.
No arbitrary PJL, identity strings, copies/duplex guesses or automatic retries.
Use with GPL codec adaptations; see licenses/JBIG-GPL-2.0.txt.
"""
from dataclasses import dataclass
from . import print_jbig,print_jbig_tpb,print_jbig_at
from .print_zjs import (WireFault,MonoPage,JbigFraming,Chunk,UIntItem,integer,immutable,
                        MAGIC,MAX_STREAM,START_DOC,END_DOC,END_PAGE)

PROLOGUE=b'\x1bE\x1b%-12345X@PJL ENTER LANGUAGE=ZJS\n'
BASELINE='three-line'
TWO_LINE_TP='two-line-tp'
TWO_LINE_AT16='two-line-at16'
CODECS=(BASELINE,TWO_LINE_TP,TWO_LINE_AT16)
MAX_PAGES=32


@dataclass(frozen=True)
class RasterPage:
    settings: MonoPage
    bitmap: bytes
    stripe_height: int
    codec: str

    def __post_init__(self):
        if type(self.settings) is not MonoPage: raise WireFault('Explicit MonoPage required')
        integer(self.settings.raster_width,1,65535)
        integer(self.stripe_height,1,65535)
        immutable(self.bitmap,8*1024*1024)
        if len(self.bitmap)!=self.settings.raster_width//8*self.settings.height:
            raise WireFault('Exact complete DWORD-aligned raster required; no missing pixels')
        if type(self.codec) is not str or self.codec not in CODECS:
            raise WireFault('Explicit supported codec required')
        if self.settings.raster_width*self.settings.height>print_jbig.MAX_PIXELS:
            raise WireFault('Page pixel budget')


def build_job(pages,*,max_job_bytes):
    """Return one complete bounded reference-profile byte job, atomically.

    Every page is encoded here from supplied packed pixels, never an opaque
    precompressed body. No physical printable-area/BIH acceptance claim.
    Pagecount item remains upstream's 0 (unspecified), not measured zero pages.
    Final END_DOC is the LJZjStream override; no invented PJL EOJ/UEL suffix.
    """
    integer(max_job_bytes,1,MAX_STREAM)
    if type(pages) is not tuple or not 1<=len(pages)<=MAX_PAGES or any(type(p) is not RasterPage for p in pages):
        raise WireFault('Bounded nonempty tuple of RasterPage required')
    if sum(p.settings.raster_width*p.settings.height for p in pages)>print_jbig.MAX_PIXELS or sum(len(p.bitmap) for p in pages)>8*1024*1024:
        raise WireFault('Aggregate job raster budget')
    start=Chunk(START_DOC,(UIntItem(1,0),UIntItem(0,0),UIntItem(2,1)),b'').to_wire()
    # Minimum: START_PAGE184 + BIH36 + padded HID32 + END_JBIG16 + END_PAGE16.
    if len(PROLOGUE)+4+len(start)+284*len(pages)+16>max_job_bytes:
        raise WireFault('Job budget below minimum framing size')
    out=bytearray(PROLOGUE+MAGIC+start)
    for page in pages:
        settings=page.settings
        # Reserve minimal frame overhead + document end; further HID headers
        # may still exhaust the budget. Failure returns no partial byte job.
        remaining=max_job_bytes-len(out)-16
        codec={BASELINE:print_jbig.encode,TWO_LINE_TP:print_jbig_tpb.encode,TWO_LINE_AT16:print_jbig_at.encode}[page.codec]
        encoded=codec(page.bitmap,settings.raster_width,settings.height,
                      stripe_height=page.stripe_height,max_output=min(MAX_STREAM-4096,remaining-248))
        framed=JbigFraming(encoded[:20],encoded[20:])
        chunks=(settings.start_chunk(),)+framed.chunks()+(Chunk(END_PAGE,(),b''),)
        size=sum(16+12*len(c.items)+len(c.data) for c in chunks)
        if size>remaining: raise WireFault('Encoded job budget exhausted')
        for chunk in chunks: out.extend(chunk.to_wire())
    out.extend(Chunk(END_DOC,(),b'').to_wire())
    return bytes(out)
