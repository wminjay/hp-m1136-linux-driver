#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""One fixed nonsensitive first-paper candidate. OFFLINE: never submits a job.

Uses the existing PGM/render/JBIG/export pipeline unchanged. All glyphs and
geometry are constructed here, without installed fonts, external images, HP
runtime or private documents. Existing output paths are never overwritten.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from driver_reimplementation.print_export import export_bundle
from driver_reimplementation.print_input import prepare_job
from driver_reimplementation.print_render import RenderPlan
from driver_reimplementation.print_zjs import MonoPage

WIDTH, HEIGHT, DPI = 4961, 7016, 600
CODEC = 'two-line-tp'  # Existing fixed two-line/typical-prediction profile; no adaptive movement.
# Hand-specified 5x7 pixel glyphs. Rows are 5-bit masks, not external font assets.
FONT = {
 ' ': (0,0,0,0,0,0,0), 'A': (14,17,17,31,17,17,17), 'B': (30,17,17,30,17,17,30),
 'C': (14,17,16,16,16,17,14), 'D': (30,17,17,17,17,17,30), 'E': (31,16,16,30,16,16,31),
 'F': (31,16,16,30,16,16,16), 'G': (14,17,16,23,17,17,15), 'H': (17,17,17,31,17,17,17),
 'I': (31,4,4,4,4,4,31), 'J': (7,2,2,2,18,18,12), 'K': (17,18,20,24,20,18,17),
 'L': (16,16,16,16,16,16,31), 'M': (17,27,21,21,17,17,17), 'N': (17,25,21,19,17,17,17),
 'O': (14,17,17,17,17,17,14), 'P': (30,17,17,30,16,16,16), 'Q': (14,17,17,17,21,18,13),
 'R': (30,17,17,30,20,18,17), 'S': (15,16,16,14,1,1,30), 'T': (31,4,4,4,4,4,4),
 'U': (17,17,17,17,17,17,14), 'V': (17,17,17,17,17,10,4), 'W': (17,17,17,21,21,21,10),
 'X': (17,17,10,4,10,17,17), 'Y': (17,17,10,4,4,4,4), 'Z': (31,1,2,4,8,16,31),
 '0': (14,17,19,21,25,17,14), '1': (4,12,4,4,4,4,14), '2': (14,17,1,2,4,8,31),
 '3': (30,1,1,14,1,1,30), '4': (2,6,10,18,31,2,2), '5': (31,16,16,30,1,1,30),
 '6': (14,16,16,30,17,17,14), '7': (31,1,2,4,8,8,8), '8': (14,17,17,14,17,17,14),
 '9': (14,17,17,15,1,1,14), '-': (0,0,0,31,0,0,0),
}


def px(mm):
    if type(mm) is not int or mm < 0: raise ValueError('Nonnegative integer millimetres required')
    return (mm * 3000 + 63) // 127  # round(mm * 600 / 25.4), no floating-point placement


class Canvas:
    def __init__(self, width, height):
        if type(width) is not int or type(height) is not int or not 1 <= width <= WIDTH or not 1 <= height <= HEIGHT:
            raise ValueError('Bounded canvas required')
        self.width, self.height = width, height
        self.data = bytearray(b'\xff' * (width * height))

    def rect(self, x, y, w, h, value=0):
        if any(type(n) is not int for n in (x,y,w,h,value)) or value not in (0,255) or min(x,y) < 0 or min(w,h) <= 0:
            raise ValueError('Exact binary rectangle required')
        if x+w > self.width or y+h > self.height: raise ValueError('No implicit clipping')
        row = bytes([value]) * w
        for line in range(y,y+h): self.data[line*self.width+x:line*self.width+x+w] = row

    def box(self, x, y, w, h, thickness=3):
        if type(thickness) is not int or thickness < 1 or min(w,h) < 2*thickness:
            raise ValueError('Invalid outline')
        self.rect(x,y,w,thickness); self.rect(x,y+h-thickness,w,thickness)
        self.rect(x,y,thickness,h); self.rect(x+w-thickness,y,thickness,h)

    def text(self, x, y, text, scale=8, value=0):
        if type(text) is not str or any(c not in FONT for c in text) or type(scale) is not int or not 1 <= scale <= 16:
            raise ValueError('Fixed uppercase glyphs and scale required')
        if x < 0 or y < 0 or x+len(text)*6*scale > self.width or y+7*scale > self.height:
            raise ValueError('Text must fit completely')
        for index, char in enumerate(text):
            for yy, row in enumerate(FONT[char]):
                for xx in range(5):
                    if row & (1 << (4-xx)): self.rect(x+(index*6+xx)*scale,y+yy*scale,scale,scale,value)


def make_pattern():
    c = Canvas(WIDTH,HEIGHT)
    c.box(px(10),px(10),px(200)-px(10)+1,px(287)-px(10)+1)
    corners = (('TL',15,15),('TR',182,15),('BL',15,273),('BR',182,273))
    for label,x,y in corners:
        c.box(px(x),px(y),px(13),px(9)); c.text(px(x+2),px(y+2),label,10)
    c.text(px(71),px(21),'FIRST INDEPENDENT PRINT',12)
    c.text(px(85),px(29),'A4 600 DPI 1 PAGE',9)
    c.text(px(101),px(51),'TOP',9)
    # Upward arrow, with no reliance on a font's orientation.
    c.rect(px(104),px(38),px(2),px(12))
    for row in range(px(6)):
        half=row; c.rect(px(105)-half,px(35)+row,2*half+1,1)
    # Horizontal 100 mm span; ticks lie at individually rounded whole-mm coordinates.
    c.rect(px(50),px(60),px(150)-px(50)+1,3)
    for mm in range(101):
        tick=px(4 if mm%10==0 else (3 if mm%5==0 else 2))
        c.rect(px(50+mm),px(60),3,tick)
    c.text(px(87),px(67),'100 MM',10)
    c.rect(px(40),px(100),3,px(200)-px(100)+1)
    for mm in range(101):
        tick=px(4 if mm%10==0 else (3 if mm%5==0 else 2))
        c.rect(px(40),px(100+mm),tick,3)
    c.text(px(24),px(145),'100',8); c.text(px(25),px(150),'MM',8)
    c.rect(px(65),px(100),px(20),px(20))
    c.text(px(68),px(108),'BLACK',8,255)
    c.box(px(105),px(100),px(20),px(20)); c.text(px(108),px(108),'WHITE',8)
    for yy in range(20):
        for xx in range(20):
            if (xx+yy)%2==0:
                c.rect(px(145+xx),px(100+yy),px(146+xx)-px(145+xx),px(101+yy)-px(100+yy))
    c.text(px(65),px(125),'20 MM',8); c.text(px(143),px(125),'CHECK 1 MM',7)
    for index,thickness in enumerate((1,2,3,6)):
        c.rect(px(65),px(150+index*7),px(100),thickness)
        c.text(px(170),px(149+index*7),str(thickness)+' PX',7)
    c.text(px(66),px(183),'LINE WIDTH 1 2 3 6 PX',8)
    c.text(px(65),px(233),'TEST 01 - ONE COPY',9)
    c.text(px(65),px(242),'NO AUTO RETRY',9)
    c.text(px(65),px(264),'BOTTOM END OF PAGE',9)
    black = c.data.count(0)
    if not 0 < black < WIDTH*HEIGHT*0.03: raise ValueError('Unexpectedly dense test image')
    horizontal=px(150)-px(50); vertical=px(200)-px(100)
    geometry = dict(width=WIDTH,height=HEIGHT,dpi=DPI,page_mm=[210,297],border_nominal_mm=10,
                    black_pixels=black,black_fraction=black/(WIDTH*HEIGHT),
                    horizontal_ruler_pixels=horizontal,vertical_ruler_pixels=vertical,
                    horizontal_ruler_mm=horizontal*25.4/DPI,vertical_ruler_mm=vertical*25.4/DPI,
                    corner_labels=[x[0] for x in corners],line_width_pixels=[1,2,3,6],
                    input_samples=[0,255],threshold=128,codec=CODEC,adaptive_template_movement=False,
                    physical_geometry_and_polarity_verified=False,printing_authorized=False)
    return f'P5\n{WIDTH} {HEIGHT}\n255\n'.encode('ascii') + bytes(c.data), geometry


def png_preview(bitmap, raster_width, width, height):
    if (type(bitmap) is not bytes or any(type(n) is not int for n in (raster_width,width,height))
            or not 1 <= height <= HEIGHT or not 1 <= width <= WIDTH or not width <= raster_width <= 4992
            or raster_width%8 or len(bitmap) != raster_width//8*height):
        raise ValueError('Exact packed raster required')
    def chunk(kind,data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    stride=raster_width//8; visible=(width+7)//8; invert=bytes(255-n for n in range(256))
    rows=b''.join(b'\0'+bitmap[y*stride:y*stride+visible].translate(invert) for y in range(height))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,1,0,0,0,0))+
            chunk(b'pHYs',struct.pack('>IIB',23622,23622,1))+chunk(b'IDAT',zlib.compress(rows,9))+chunk(b'IEND',b''))


def write_new(path,data):
    with path.open('xb') as f: f.write(data); f.flush(); os.fsync(f.fileno())


def prepare(directory):
    """Single-threaded CLI helper; create NEW data, never a submission command."""
    previous=os.umask(0o077)
    try: return _prepare(directory)
    finally: os.umask(previous)


def _prepare(directory):
    directory=Path(directory)
    if os.path.lexists(directory): raise FileExistsError('Candidate output already exists; no overwrite')
    pgm,geometry=make_pattern()
    settings=MonoPage(WIDTH,HEIGHT,DPI,DPI,9,7,0,0)
    plan=RenderPlan(0,False,0,0,'threshold',128,0,0)
    prepared=prepare_job((pgm,),settings,plan,stripe_height=128,codec=CODEC,max_job_bytes=16*1024*1024)
    directory.mkdir(mode=0o700)
    write_new(directory/'geometry.json',(json.dumps(geometry,indent=2)+'\n').encode())
    manifest=export_bundle(prepared,directory/'bundle')
    raster=prepared.rendered[0].raster
    write_new(directory/'preview.png',png_preview(raster.bitmap,settings.raster_width,WIDTH,HEIGHT))
    summary=dict(schema='m1136-first-paper-candidate-v1',pages=1,copies=1,simplex=True,
                 job=manifest['files']['offline-only.job'],manifest_sha256=hashlib.sha256((directory/'bundle/manifest.json').read_bytes()).hexdigest(),
                 preview_sha256=hashlib.sha256((directory/'preview.png').read_bytes()).hexdigest(),
                 geometry=geometry,transport_attempted=False,printing_authorized=False,
                 device_acceptance_verified=False,uses_existing_encoder_without_changes=True)
    write_new(directory/'candidate.json',(json.dumps(summary,indent=2)+'\n').encode())
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try: os.fsync(fd)
    finally: os.close(fd)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output-dir',required=True)
    args=parser.parse_args()
    try: result=prepare(args.output_dir)
    except (OSError,ValueError) as exc:
        print('Candidate preparation failed; preserve partial output; no print attempted: '+type(exc).__name__,file=sys.stderr)
        return 1
    print(json.dumps(result,indent=2));return 0


if __name__=='__main__':raise SystemExit(main())
