# SPDX-License-Identifier: GPL-2.0-or-later
"""Restricted T.82 encoder, independent of HP DLLs/plugins, NOT clean-room.

QM arithmetic/table and fixed-template logic adapted from Markus Kuhn's
JBIG-KIT 2.2 jbig_ar.c/jbig.c (https://www.cl.cam.ac.uk/~mgk25/jbigkit/).
Modified/translated to bounded, immutable-input Python on 2026-11-08.
This is not the upstream program. No warranty; redistribution/modification
under GNU GPL version 2 or later. See licenses/JBIG-GPL-2.0.txt.

One plane, no resolution layers, three-line template, no TP/DP/AT movement,
order=0/options=0; explicit stripe height; normal stripe continuation.
No device I/O, external encoder call, image repair, or grayscale halftoning.
"""
import struct
from .print_zjs import WireFault,integer,immutable,JbigFraming,mono_fragment,MonoPage
from .print_jbig_tables import LSZ,NMPS,NLPS

MAX_PIXELS=64*1024*1024
MAX_OUTPUT=16*1024*1024


class _QM:
    """Internal per-stripe state, probability states shared only within image."""
    def __init__(self,states,budget):
        self.states=states; self.budget=budget; self.out=bytearray()
        self.a=0x10000; self.c=0; self.ct=11; self.pending=-1; self.ff=0

    def byte(self,value):
        if len(self.out)>=self.budget: raise WireFault('JBIG output budget exhausted')
        self.out.append(value)

    def escaped(self,value):
        self.byte(value)
        if value==255: self.byte(0)

    def repeat(self,value,count):
        if count>self.budget-len(self.out): raise WireFault('JBIG output budget exhausted')
        self.out.extend(bytes((value,))*count)

    def symbol(self,context,bit):
        state=self.states[context]; index=state&127; q=LSZ[index]
        self.a-=q
        if ((bit<<7)^state)&128: # Boolean MPS comparison, states use high bit.
            if self.a>=q:
                self.c+=self.a; self.a=q
            self.states[context]=(state&128)^NLPS[index]
        else:
            if self.a>=0x8000: return
            if self.a<q:
                self.c+=self.a; self.a=q
            self.states[context]=(state&128)|NMPS[index]
        while True:
            self.a<<=1; self.c<<=1; self.ct-=1
            if not self.ct:
                value=self.c>>19
                if value>255:
                    if self.pending>=0: self.escaped(self.pending+1)
                    self.repeat(0,self.ff); self.ff=0; self.pending=value&255
                elif value==255:
                    self.ff+=1
                else:
                    if self.pending>=0: self.byte(self.pending)
                    for _ in range(self.ff): self.escaped(255)
                    self.ff=0; self.pending=value
                self.c&=0x7ffff; self.ct=8
            if self.a>=0x8000: break

    def finish(self):
        rounded=(self.a-1+self.c)&0xffff0000
        self.c=(rounded+0x8000 if rounded<self.c else rounded)<<self.ct
        if self.c&0xf8000000:
            if self.pending>=0: self.escaped(self.pending+1)
            if self.c&0x7fff800: self.repeat(0,self.ff)
        else:
            if self.pending>=0: self.byte(self.pending)
            for _ in range(self.ff): self.escaped(255)
        if self.c&0x7fff800:
            self.escaped((self.c>>19)&255)
            if self.c&0x7f800: self.escaped((self.c>>11)&255)
        # Arithmetic PSCD canonical termination, NOT removal of image pixels
        # or unknown trailing bytes in supplied compressed input.
        while self.out and self.out[-1]==0: self.out.pop()
        if self.out and self.out[-1]==255: self.byte(0)
        self.byte(255); self.byte(2) # SDNORM: preserve probabilities/row context.
        return bytes(self.out)


def encode(bitmap,width,height,*,stripe_height,max_output):
    """Encode exact compact MSB-first rows; require zero unused rightmost bits.

    Input stride is ceil(width/8), NOT Windows DWORD alignment. The caller must
    explicitly supply any intended padded raster width. Returns a full BIH+BID
    only on success. Visible exceptions expose no partial stream or side effect.
    """
    integer(width,1,65535); integer(height,1,65535); integer(stripe_height,1,65535)
    integer(max_output,22,MAX_OUTPUT)
    if width*height>MAX_PIXELS: raise WireFault('JBIG pixel budget exhausted')
    stride=(width+7)//8
    immutable(bitmap,8*1024*1024)
    if len(bitmap)!=stride*height: raise WireFault('Exact compact bitmap required; no missing rows or padding guesses')
    if width%8:
        mask=(1<<(8-width%8))-1
        if any(bitmap[y*stride+stride-1]&mask for y in range(height)):
            raise WireFault('Nonzero unused bits; caller must supply canonical bitmap')
    output=bytearray(struct.pack('>BBBBIIIBBBB',0,0,1,0,width,height,stripe_height,0,0,0,0))
    states=bytearray(1024)
    for first in range(0,height,stripe_height):
        coder=_QM(states,max_output-len(output))
        for y in range(first,min(height,first+stripe_height)):
            base=y*stride
            left=0; above=(bitmap[base-stride]<<8) if y else 0
            older=(bitmap[base-2*stride]<<8) if y>1 else 0
            for bx in range(stride):
                left|=bitmap[base+bx]
                if bx+1<stride:
                    if y: above|=bitmap[base-stride+bx+1]
                    if y>1: older|=bitmap[base-2*stride+bx+1]
                for _ in range(min(8,width-bx*8)):
                    left=(left<<1)&0x7ff; above=(above<<1)&0x7ffff; older=(older<<1)&0x3ffff
                    context=((older>>8)&0x380)|((above>>12)&0x7c)|((left>>9)&3)
                    coder.symbol(context,(left>>8)&1)
        output.extend(coder.finish())
    return bytes(output)


def encode_mono_fragment(page,bitmap,*,stripe_height,max_jbig_output):
    """Compact packed raster -> genuine limited-profile JBIG -> ZJS framing.

    Still not a full PJL print job or proof the printer accepts this profile.
    Bitmap width must equal page.raster_width, including explicit stride pixels.
    """
    if type(page) is not MonoPage: raise WireFault('Explicit MonoPage required')
    encoded=encode(bitmap,page.raster_width,page.height,stripe_height=stripe_height,max_output=max_jbig_output)
    return mono_fragment(page,JbigFraming(encoded[:20],encoded[20:]))
