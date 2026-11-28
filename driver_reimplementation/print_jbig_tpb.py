# SPDX-License-Identifier: GPL-2.0-or-later
"""Single-plane fixed two-line JBIG with typical prediction, no device I/O.

Template/TP logic adapted from Markus Kuhn's JBIG-KIT 2.2 jbig.c, 2026-11-08.
Not upstream, not clean-room; GNU GPL version 2 or later, NO WARRANTY.
See licenses/JBIG-GPL-2.0.txt. Reuses the GPL QM implementation in print_jbig.

ORDER=3, OPTIONS=0x5c match SD constructor fields, NOT a verified device job
configuration. TP/DP differential flags are inert at D=0; no differential
layers, AT movement, SDRST, alternate order, or vendor ABI is implemented.
"""
import struct
from .print_jbig import _QM,MAX_PIXELS,MAX_OUTPUT
from .print_zjs import integer,immutable,WireFault


def encode(bitmap,width,height,*,stripe_height,max_output):
    integer(width,1,65535);integer(height,1,65535);integer(stripe_height,1,65535)
    integer(max_output,22,MAX_OUTPUT)
    if width*height>MAX_PIXELS: raise WireFault('JBIG pixel budget exhausted')
    stride=(width+7)//8;immutable(bitmap,8*1024*1024)
    if len(bitmap)!=stride*height: raise WireFault('Exact compact bitmap required')
    if width%8:
        mask=(1<<(8-width%8))-1
        if any(bitmap[(y+1)*stride-1]&mask for y in range(height)):
            raise WireFault('Nonzero unused bits; no implicit source repair')
    out=bytearray(struct.pack('>BBBBIIIBBBB',0,0,1,0,width,height,stripe_height,0,0,3,0x5c))
    states=bytearray(1024);previous=bytes(stride);ltp_old=False
    for first in range(0,height,stripe_height):
        coder=_QM(states,max_output-len(out))
        for y in range(first,min(height,first+stripe_height)):
            base=y*stride;row=bitmap[base:base+stride];typical=(row==previous)
            coder.symbol(0x195,int(typical==ltp_old));ltp_old=typical
            if not typical:
                left=0;above=previous[0]<<8
                for bx in range(stride):
                    left|=row[bx]
                    if bx+1<stride: above|=previous[bx+1]
                    for _ in range(min(8,width-bx*8)):
                        left=(left<<1)&0x1fff;above=(above<<1)&0xfffff
                        coder.symbol(((above>>10)&0x3f0)|((left>>9)&0xf),(left>>8)&1)
            previous=row
        out.extend(coder.finish())
    return bytes(out)
