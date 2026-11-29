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
                        MAGIC,MAX_CHUNKS,MAX_STREAM,START_DOC,END_DOC,END_PAGE)

PROLOGUE=b'\x1bE\x1b%-12345X@PJL ENTER LANGUAGE=ZJS\n'
BASELINE='three-line'
TWO_LINE_TP='two-line-tp'
TWO_LINE_AT16='two-line-at16'
CODECS=(BASELINE,TWO_LINE_TP,TWO_LINE_AT16)
MAX_PAGES=32
MAX_COPIES=0x7fffffff
MAX_COLLATED_PIXELS=128*1024*1024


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


def build_job(pages,*,max_job_bytes,collated_sets=None):
    """Return one complete bounded reference-profile byte job, atomically.

    Every page is encoded here from supplied packed pixels, never an opaque
    precompressed body. No physical printable-area/BIH acceptance claim.
    Pagecount item remains upstream's 0 (unspecified), not measured zero pages.
    Final END_DOC is the LJZjStream override; no invented PJL EOJ/UEL suffix.
    An explicit collated set count repeats the compressed pages within the
    same job, with one device copy per page.
    """
    integer(max_job_bytes,1,MAX_STREAM)
    if type(pages) is not tuple or not 1<=len(pages)<=MAX_PAGES or any(type(p) is not RasterPage for p in pages):
        raise WireFault('Bounded nonempty tuple of RasterPage required')
    sets=1 if collated_sets is None else integer(collated_sets,1,MAX_COPIES)
    pixel_limit=print_jbig.MAX_PIXELS if collated_sets is None else MAX_COLLATED_PIXELS
    if sum(p.settings.raster_width*p.settings.height for p in pages)>pixel_limit or sum(len(p.bitmap) for p in pages)>pixel_limit//8:
        raise WireFault('Aggregate job raster budget')
    start=Chunk(START_DOC,(UIntItem(1,0),UIntItem(0,0),UIntItem(2,1)),b'').to_wire()
    end=Chunk(END_DOC,(),b'').to_wire()
    out=bytearray(PROLOGUE+MAGIC+start)
    pages_start=len(out)
    set_budget=(max_job_bytes-pages_start-len(end))//sets
    # Minimum: START_PAGE184 + BIH36 + padded HID32 + END_JBIG16 + END_PAGE16.
    if 284*len(pages)>set_budget or (collated_sets is not None and 5*len(pages)*sets+2>MAX_CHUNKS):
        raise WireFault('Job budget below minimum framing size')
    chunk_count=0
    for page in pages:
        settings=page.settings
        # Reserve minimal frame overhead + document end; further HID headers
        # may still exhaust the budget. Failure returns no partial byte job.
        remaining=set_budget-(len(out)-pages_start)
        codec={BASELINE:print_jbig.encode,TWO_LINE_TP:print_jbig_tpb.encode,TWO_LINE_AT16:print_jbig_at.encode}[page.codec]
        encoded=codec(page.bitmap,settings.raster_width,settings.height,
                      stripe_height=page.stripe_height,max_output=min(MAX_STREAM-4096,remaining-248))
        framed=JbigFraming(encoded[:20],encoded[20:])
        chunks=(settings.start_chunk(),)+framed.chunks()+(Chunk(END_PAGE,(),b''),)
        size=sum(16+12*len(c.items)+len(c.data) for c in chunks)
        if size>remaining: raise WireFault('Encoded job budget exhausted')
        chunk_count+=len(chunks)
        if collated_sets is not None and chunk_count*sets+2>MAX_CHUNKS:
            raise WireFault('Collated job chunk budget exhausted')
        for chunk in chunks: out.extend(chunk.to_wire())
    if sets>1: out.extend(out[pages_start:]*(sets-1))
    out.extend(end)
    return bytes(out)
