# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit Gray8 -> packed mono raster, not HP FED or Windows equivalence.

New deterministic threshold/Bayer4 implementation, no external image library.
0=black/255=white in the supplied intensity samples; output 1=marked/0=white.
An explicit immutable intensity table can precede quantization. Device toner
polarity, optical response and physical margins remain unproved.
Original immutable source bytes (including row padding) are retained separately
from intentionally lossy rendered pixels. No missing samples repaired, crop,
resampling, automatic fit, image I/O, printer I/O or transport implied.
GPL v2 or later; see licenses/JBIG-GPL-2.0.txt for the combined codec path.
"""
from dataclasses import dataclass
from .print_zjs import MonoPage,WireFault,integer,immutable
from .print_job import RasterPage,CODECS

MAX_SOURCE=64*1024*1024
BAYER4=((0,8,2,10),(12,4,14,6),(3,11,1,9),(15,7,13,5))


@dataclass(frozen=True)
class GrayRaster:
    width: int
    height: int
    stride: int
    row_order: str
    data: bytes

    def __post_init__(self):
        integer(self.width,1,65535);integer(self.height,1,65535)
        integer(self.stride,self.width,MAX_SOURCE//self.height)
        immutable(self.data,MAX_SOURCE)
        if len(self.data)!=self.stride*self.height:raise WireFault('Exact Gray8 extent required; no repair or trailing data')
        if type(self.row_order) is not str or self.row_order not in ('top-down','bottom-up'):
            raise WireFault('Explicit source row order required')


@dataclass(frozen=True)
class RenderPlan:
    rotation: int
    mirror_x: bool
    left: int
    top: int
    method: str
    threshold: object
    phase_x: int
    phase_y: int
    intensity_table: object = None

    def __post_init__(self):
        integer(self.rotation,0,270)
        if self.rotation not in (0,90,180,270):raise WireFault('Only exact clockwise quarter turns supported')
        if type(self.mirror_x) is not bool:raise WireFault('Explicit boolean source-horizontal mirror required')
        integer(self.left,0,65535);integer(self.top,0,65535)
        integer(self.phase_x,0,3);integer(self.phase_y,0,3)
        if type(self.method) is not str or self.method not in ('threshold','bayer4'):raise WireFault('Explicit render method required')
        if self.method=='threshold':
            integer(self.threshold,1,255)
            if self.phase_x or self.phase_y:raise WireFault('Threshold mode has no dither phase')
        elif self.threshold is not None:raise WireFault('Bayer4 uses cell thresholds; no ignored threshold parameter')
        if self.intensity_table is not None:
            immutable(self.intensity_table,256)
            if len(self.intensity_table)!=256:raise WireFault('Exact immutable Gray8 intensity table required')


@dataclass(frozen=True)
class RenderedPage:
    source: GrayRaster
    plan: RenderPlan
    raster: RasterPage


def render(source,settings,plan,*,stripe_height,codec):
    """Mirror source x first, then clockwise rotate, then place without clipping.

    Page dimensions define an explicit pixel canvas, not inferred physical
    paper margins. The complete transformed source must fit. Only intentionally
    uncovered canvas and DWORD stride pixels are initialized white.
    Bayer phase is anchored in destination canvas coordinates after placement.
    """
    if type(source) is not GrayRaster or type(settings) is not MonoPage or type(plan) is not RenderPlan:
        raise WireFault('Exact source, page settings and render plan required')
    w,h=source.width,source.height;rw=settings.raster_width
    integer(rw,1,65535)
    if rw*settings.height>64*1024*1024 or rw//8*settings.height>8*1024*1024:
        raise WireFault('Rendered page budget')
    tw,th=(h,w) if plan.rotation in (90,270) else (w,h)
    if plan.left+tw>settings.width or plan.top+th>settings.height:
        raise WireFault('Complete transformed source must fit; no implicit clipping or fit')
    # Validate downstream parameters before allocating/visiting source pixels.
    integer(stripe_height,1,65535)
    if type(codec) is not str or codec not in CODECS:raise WireFault('Explicit supported codec required')
    out=bytearray(rw//8*settings.height)
    mx=w-1 if plan.mirror_x else 0;dx=-1 if plan.mirror_x else 1
    step_x,step_y={0:(dx,0),90:(0,dx),180:(-dx,0),270:(0,-dx)}[plan.rotation]
    step=step_y*rw+step_x;data=source.data
    fixed=(plan.threshold,)*4 if plan.method=='threshold' else None
    for y in range(h):
        if plan.rotation==0:u,v=mx,y
        elif plan.rotation==90:u,v=h-1-y,mx
        elif plan.rotation==180:u,v=w-1-mx,h-1-y
        else:u,v=y,w-1-mx
        u+=plan.left;v+=plan.top;position=v*rw+u
        cuts=fixed or tuple(8+16*BAYER4[(v+k*step_y+plan.phase_y)&3][(u+k*step_x+plan.phase_x)&3] for k in range(4))
        base=(y if source.row_order=='top-down' else h-1-y)*source.stride
        for x in range(w):
            value=data[base+x]
            if plan.intensity_table is not None:value=plan.intensity_table[value]
            if value<cuts[x&3]:out[position>>3]|=1<<(7-(position&7))
            position+=step
    return RenderedPage(source,plan,RasterPage(settings,bytes(out),stripe_height,codec))
