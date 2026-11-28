# SPDX-License-Identifier: GPL-2.0-or-later
"""Two-line TP JBIG, MX=16, immediate adaptive template movement.

Selection/statistics/ATMOVE arrangement adapted from Markus Kuhn's JBIG-KIT
2.2 jbig.c. Modified Python implementation; GPL v2 or later, NO WARRANTY;
see licenses/JBIG-GPL-2.0.txt. Not clean-room or Windows heuristic equivalence.
No delayed ATMOVE, forced initial TX, differential layers or SDRST.
"""
import struct
from .print_jbig import _QM,MAX_PIXELS,MAX_OUTPUT
from .print_zjs import WireFault,integer,immutable

MX=16


def _choose(counts,total,current):
    """One decision per stripe, after >2048 sampled non-typical pixels."""
    best=0;highest=0;lowest=total
    for t in range(5,MX+1):
        highest=max(highest,counts[t]);lowest=min(lowest,counts[t])
        if counts[t]>counts[best]:best=t
    missed=total-highest;gain=highest-counts[current]
    if (missed<(total>>3) and gain>missed and gain>(total>>4)
        and highest-(total-counts[current])>missed
        and highest-(total-counts[current])>(total>>4)
        and highest-lowest>(total>>2)
        and (current or max(counts[0],highest)-min(counts[0],lowest)>(total>>3))):
        return best
    return None


def encode(bitmap,width,height,*,stripe_height,max_output):
    integer(width,1,65535);integer(height,1,65535);integer(stripe_height,1,65535);integer(max_output,22,MAX_OUTPUT)
    if width*height>MAX_PIXELS:raise WireFault('JBIG pixel budget exhausted')
    stride=(width+7)//8;immutable(bitmap,8*1024*1024)
    if len(bitmap)!=stride*height:raise WireFault('Exact compact bitmap required')
    if width%8:
        mask=(1<<(8-width%8))-1
        if any(bitmap[(y+1)*stride-1]&mask for y in range(height)):raise WireFault('Nonzero unused bits; no source repair')
    out=bytearray(struct.pack('>BBBBIIIBBBB',0,0,1,0,width,height,stripe_height,MX,0,3,0x5c))
    states=bytearray(1024);previous=bytes(stride);ltp_old=False;tx=0
    for first in range(0,height,stripe_height):
        coder=_QM(states,max_output-len(out));counts=[0]*(MX+1);total=0;decided=False;marker=b''
        for y in range(first,min(height,first+stripe_height)):
            if not decided and total>2048:
                chosen=_choose(counts,total,tx);decided=True
                if chosen is not None:
                    tx=chosen;marker=struct.pack('>BBIBB',255,6,y-first,tx,0)
                    # Prefix is separate from arithmetic bytes: reserve its full
                    # extent even though bytes already emitted by QM stay private.
                    coder.budget-=len(marker)
                    if len(coder.out)>coder.budget:raise WireFault('ATMOVE output budget exhausted')
            # Last-row statistics cannot affect another decision in this stripe.
            collect=not decided and y+1<min(height,first+stripe_height)
            base=y*stride;row=bitmap[base:base+stride];typical=row==previous
            coder.symbol(0x195,int(typical==ltp_old));ltp_old=typical
            if not typical:
                left=0;above=previous[0]<<8
                for bx in range(stride):
                    left|=row[bx]
                    if bx+1<stride:above|=previous[bx+1]
                    for bit_in_byte in range(min(8,width-bx*8)):
                        x=bx*8+bit_in_byte
                        left=(left<<1)&0x1ffffff;above=(above<<1)&0xfffff
                        bit=(left>>8)&1
                        context=(((above>>10)&0x3e0)|((left>>(4+tx))&0x10)) if tx else ((above>>10)&0x3f0)
                        coder.symbol(context|((left>>9)&15),bit)
                        if collect and MX<=x<width-2:
                            counts[0]+=((above>>14)&1)==bit
                            for t in range(5,MX+1):counts[t]+=((left>>(8+t))&1)==bit
                            total+=1
            previous=row
        # The marker precedes this SDE, but LCT applies only at its declared row.
        # Probabilities, TX and previous row persist across SDNORM stripes.
        body=coder.finish();out.extend(marker);out.extend(body)
    return bytes(out)
