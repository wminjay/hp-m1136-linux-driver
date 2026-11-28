"""Generate cross-platform native printing fixtures from Python and public JBIG.

This executes synthetic codecs/files only. The reference uses the already
reviewed two y-2 guards from print-atmove; it does not load an HP binary.
Run this file with --output NEW_DIRECTORY; the resulting cases.bin is portable.
"""
import argparse
import dataclasses
import hashlib
import json
from pathlib import Path
import random
import struct
import subprocess
from driver_reimplementation import print_jbig, print_jbig_tpb, print_jbig_at
from driver_reimplementation.print_job import RasterPage, CODECS, PROLOGUE
from driver_reimplementation.print_copies import build_copies_job
from driver_reimplementation.print_zjs import MonoPage, decode_stream
from test_print_atmove import periodic, markers

ROOT = Path(__file__).resolve().parent
MAX = 16 * 1024 * 1024
CODEC = (print_jbig.encode, print_jbig_tpb.encode, print_jbig_at.encode)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclasses.dataclass(frozen=True)
class Page:
    raw: bytes
    w: int
    h: int
    stripe: int
    mode: int
    logical: int = 32
    xres: int = 600
    yres: int = 600
    paper: int = 9
    source: int = 7
    media: int = 0
    toner: int = 0

    def python(self):
        return RasterPage(MonoPage(self.logical, self.h, self.xres, self.yres,
                                  self.paper, self.source, self.media, self.toner),
                          self.raw, self.stripe, CODECS[self.mode])


def random_bits(w, h, seed):
    stride = (w + 7) // 8
    raw = bytearray(random.Random(seed).randbytes(stride * h))
    if w % 8:
        for y in range(h):
            raw[(y + 1) * stride - 1] &= 255 << (8 - w % 8) & 255
    return bytes(raw)


def generate(reference):
    cases, checks, cache = [], [], {}
    def encoded(p):
        key = (p.raw, p.w, p.h, p.stripe, p.mode)
        if key not in cache:
            py = CODEC[p.mode](p.raw, p.w, p.h, stripe_height=p.stripe, max_output=MAX)
            public = reference(0, p, p.raw)
            assert py == public, ('public encoder', p.w, p.h, p.stripe, p.mode)
            assert reference(1, p, public) == p.raw, ('public decoder', p.w, p.h, p.stripe, p.mode)
            cache[key] = py
            checks.append(dict(width=p.w, height=p.h, stripe=p.stripe, codec=p.mode,
                               raw_sha256=hashlib.sha256(p.raw).hexdigest(), encoded_bytes=len(py),
                               encoded_sha256=hashlib.sha256(py).hexdigest(),
                               at_moves=len(markers(py)) if p.mode == 2 else 0))
        return cache[key]
    def add(label, pages, kind=0, copies=1, cap=None, subtract=0, count=None, rc=0, expected=None):
        if expected is None and rc == 0:
            if kind:
                for p in pages:
                    encoded(p)
                expected = build_copies_job(tuple(p.python() for p in pages), copies=copies, max_job_bytes=MAX)
                # Reconstruct each complete compressed image from actual ZJS chunks.
                chunks = decode_stream(expected[len(PROLOGUE):]);i = 1
                for p in pages:
                    assert chunks[i].kind == 2;i += 1
                    assert next(v.value for v in chunks[i-1].items if v.identifier == 4) == copies
                    assert chunks[i].kind == 4
                    bih = chunks[i].data;i += 1;body = b''
                    while chunks[i].kind == 5:
                        body += chunks[i].data;i += 1
                    image = encoded(p)
                    assert bih + body[:len(image)-20] == image
                    assert body[len(image)-20:] == bytes((-(len(image)-20)) % 16)
                    assert [v.kind for v in chunks[i:i+2]] == [6, 3];i += 2
                assert [v.kind for v in chunks[i:]] == [1]
            else:
                expected = encoded(pages[0])
        expected = expected or b''
        if cap is None:
            cap = max(len(expected) + 64, 1024)
        cases.append((label, kind, cap, subtract, copies, len(pages) if count is None else count, rc, expected, pages))
        return expected

    # Explicit rows, odd widths, multi-stripe history, QM carry/stuffing and TP.
    for index, (w, h) in enumerate(((1, 1), (7, 17), (9, 33), (17, 129), (32, 130), (33, 9), (127, 67))):
        for stripe in sorted({1, 2, 7, 128, h + 1}):
            stride = (w + 7) // 8
            patterns = (bytes(stride*h), random_bits(w, h, index),
                        bytes([0xa8 & (255 << (8-w%8) & 255) if w%8 else 0xa8])*stride*h)
            # Canonical repeated rows exercise TP across stripe boundaries.
            for pattern, raw in enumerate(patterns):
                for mode in range(3):
                    add(f'bitmap-{w}-{h}-{stripe}-{pattern}-{mode}', (Page(raw, w, h, stripe, mode),))
    # Actual adaptive shifts, including the strict 2048-sample boundary.
    for w, h, stripe in ((256, 128, 32), (2066, 3, 3), (2067, 3, 3), (256, 13, 1)):
        p = Page(periodic(w, h, stripe), w, h, stripe, 2)
        value = add(f'adaptive-{w}-{h}-{stripe}', (p,))
        add('adaptive-exact', (p,), cap=len(value))
        add('adaptive-short', (p,), cap=len(value)-1, rc=2)
    assert any(c['at_moves'] > 1 for c in checks)
    # Mixed modes/settings and per-page copies; source/paper/media are uint32.
    pages = tuple(Page(random_bits((w+31)//32*32, h, i), (w+31)//32*32, h, l, mode,
                       logical=w, xres=300 if i%2 else 600, paper=0xffffffff if i==2 else 9,
                       source=0xffffffff if i==1 else 7, media=i, toner=i%2)
                  for i, (w, h, l, mode) in enumerate(((1, 2, 1, 0), (33, 129, 7, 1), (127, 67, 32, 2))))
    for copies in (1, 2, 2147483647):
        job = add(f'mixed-copies-{copies}', pages, kind=1, copies=copies)
        add('mixed-exact', pages, kind=1, copies=copies, cap=len(job))
        add('mixed-short', pages, kind=1, copies=copies, cap=len(job)-1, rc=2)
    # A genuine compressed image (not an opaque body) exceeds 64KiB.
    large = Page(random_bits(512, 1100, 942), 512, 1100, 128, 1, logical=512)
    large_job = add('multi-hid', (large,), kind=1)
    hid = [c.data for c in decode_stream(large_job[len(PROLOGUE):]) if c.kind == 5]
    assert len(hid) == 2 and len(hid[0]) == 65536
    exact = Page(random_bits(512, 977, 154), 512, 977, 128, 1, logical=512)
    assert len(encoded(exact))-20 == 65536
    exact_job = add('exact-64KiB-empty-final-HID', (exact,), kind=1)
    assert [len(c.data) for c in decode_stream(exact_job[len(PROLOGUE):]) if c.kind == 5] == [65536, 0]
    add('exact-64KiB-final-budget', (exact,), kind=1, cap=len(exact_job))
    add('exact-64KiB-short-budget', (exact,), kind=1, cap=len(exact_job)-1, rc=2)
    # Full A4 at600dpi, white rows have real TP and are independently decoded.
    for mode in (1, 2):
        full = Page(bytes(4992//8*7016), 4992, 7016, 128, mode, logical=4961)
        add(f'A4-600-{mode}', (full,), kind=1)
    # Maximum bounded page count plus a failure after earlier pages encoded.
    small = Page(b'\x80\0\0\0'*4, 32, 4, 3, 0)
    add('32-pages', (small,)*32, kind=1)
    job = add('one-page', (small,), kind=1)
    add('second-page-over-budget', (small, dataclasses.replace(small, h=100, raw=random_bits(32,100,50))),
        kind=1, cap=len(job)+284, rc=2)
    for kind in (0, 1):
        add('short-workspace', (small,), kind=kind, subtract=1, rc=3)
        add('zero-capacity', (small,), kind=kind, cap=0, rc=1)
        add('tiny-capacity', (small,), kind=kind, cap=1, rc=2)
    for copies in (0, 2147483648, 0xffffffff):
        add('invalid-copies', (small,), kind=1, copies=copies, rc=1)
    for count in (0, 33):
        add('invalid-count', (small,), kind=1, count=count, rc=1)
    for field, value in (('w', 0), ('w', 65536), ('h', 0), ('stripe', 0), ('stripe', 65536), ('mode', 3), ('raw', b'\0')):
        p = dataclasses.replace(small, **{field: value})
        add('invalid-'+field, (p,), rc=1)
    add('noncanonical-bits', (Page(b'\x81', 1, 1, 1, 0),), rc=1)
    add('pixel-limit', (Page(b'\0', 65535, 65535, 1, 0),), rc=2)
    for field, value in (('logical', 0), ('logical', 33), ('xres', 0), ('yres', 65536), ('toner', 2)):
        add('invalid-page-'+field, (dataclasses.replace(small, **{field: value}),), kind=1, rc=1)
    # Both pages separately fit; repeated shared input still exceeds aggregate.
    edge = Page(bytes(4096//8*16384), 4096, 16384, 128, 1, logical=4096)
    add('aggregate-raster-limit', (edge, edge), kind=1, rc=2)
    return cases, checks


def write_fixture(path, cases):
    with path.open('wb') as f:
        f.write(b'PNJ1'+struct.pack('>I', len(cases)))
        for label, kind, cap, subtract, copies, count, rc, expected, pages in cases:
            f.write(struct.pack('>8I', kind, cap, subtract, copies, count, rc, len(expected), len(pages)))
            for p in pages:
                f.write(struct.pack('>12I', p.w,p.h,p.stripe,p.mode,len(p.raw),p.logical,p.xres,p.yres,p.paper,p.source,p.media,p.toner))
                f.write(p.raw)
            f.write(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cc', default='cc')
    args = parser.parse_args();out = args.output.resolve();out.mkdir(parents=False, exist_ok=False)
    commands = []
    def run(label, cmd, **kwargs):
        p = subprocess.run(list(map(str,cmd)), capture_output=True, timeout=180, **kwargs)
        (out/(label+'.stdout')).write_bytes(p.stdout);(out/(label+'.stderr')).write_bytes(p.stderr)
        commands.append(dict(label=label, argv=list(map(str,cmd)), exit=p.returncode))
        (out/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        if p.returncode:raise RuntimeError((label,p.returncode,p.stderr.decode(errors='replace')[:1500]))
        return p.stdout
    refdir = ROOT/'analysis/reference-source/jbigkit-2.2/jbigkit-2.2/libjbig'
    patched = ROOT/'analysis/reimplementation/print-atmove/reference-patched/jbig.c'
    assert digest(patched) == '07bad9f69b0a3a656d0ba55869fe06e6aa4a6c9b279d2ed6ad12ebce6f53ece8'
    reference = out/'public-jbig'
    run('build-reference',[args.cc,'-std=c11','-O2','-I'+str(refdir),ROOT/'tools/print_job_reference.c',patched,refdir/'jbig_ar.c','-o',reference])
    def oracle(op,p,data):
        result = subprocess.run([reference],input=b'JBR2'+struct.pack('>6I',op,p.w,p.h,p.stripe,p.mode,len(data))+data,
                                capture_output=True,timeout=90)
        assert result.returncode == 0 and not result.stderr,(op,p.w,p.h,p.stripe,p.mode,result.returncode,result.stderr)
        return result.stdout
    cases, checks = generate(oracle);fixture = out/'cases.bin';write_fixture(fixture,cases)
    (out/'cases.json').write_text(json.dumps([dict(index=i,label=c[0],kind=c[1],capacity=c[2],scratch_subtract=c[3],
        copies=c[4],count=c[5],expected_rc=c[6],expected_bytes=len(c[7]),pages=len(c[8])) for i,c in enumerate(cases)],indent=2)+'\n')
    (out/'reference-checks.json').write_text(json.dumps(checks,indent=2)+'\n')
    sources = [ROOT/'driver_reimplementation/native/print_job.c',ROOT/'test_print_job_cases.c',ROOT/'test_print_job_native.c']
    flags = ['-std=c11','-Wall','-Wextra','-Werror','-fno-builtin','-I'+str(ROOT/'driver_reimplementation/native')]
    results = {}
    for name, options in (('optimized',['-O2']),('sanitized',['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])):
        exe = out/('native-'+name)
        run('build-'+name,[args.cc,*flags,*options,*sources,'-o',exe])
        results[name] = json.loads(run('run-'+name,[exe,fixture]))
    report = dict(result='passed', fixture_bytes=fixture.stat().st_size, fixture_sha256=digest(fixture),
                  independent_images=len(checks), independent_encode_decode_calls=2*len(checks),
                  adaptive_moves=sum(c['at_moves'] for c in checks), native=results,
                  source_sha256={str(p.relative_to(ROOT)):digest(p) for p in (*sources,ROOT/'driver_reimplementation/native/print_job.h',
                      ROOT/'driver_reimplementation/native/print_job_tables.h',ROOT/'driver_reimplementation/native/print_jbig_internal.h',ROOT/'test_print_job_cases.h',Path(__file__).resolve(),
                      patched,refdir/'jbig_ar.c',refdir/'jbig.h',refdir/'jbig_ar.h',ROOT/'tools/print_job_reference.c')})
    (out/'validation.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))


if __name__ == '__main__':
    main()
