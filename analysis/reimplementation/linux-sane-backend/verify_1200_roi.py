"""Verify fixed 1200 dpi SANE negotiation with scanimage and a synthetic worker."""
import argparse
import ctypes as ct
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[3]
NATIVE = ROOT / 'driver_reimplementation/native'
WORD = ct.c_int32
INEXACT, RELOAD_OPTIONS, RELOAD_PARAMS = 1, 2, 4
GET, SET, GOOD, INVAL = 0, 1, 0, 4
PROFILE = 'gray-1200-roi-service-v1'
WORKER_ARGS = ['Gray8', '1200', '100', '100', '200', '200', '--profile', PROFILE]
PIXEL_BYTES = 1200 * 1200


class Descriptor(ct.Structure):
    _fields_ = [(name, ct.c_char_p) for name in ('name', 'title', 'description')] + [
        (name, WORD) for name in ('type', 'unit', 'size', 'capabilities', 'constraint_type')
    ] + [('constraint', ct.POINTER(WORD))]


def native_negotiation(path):
    sane = ct.CDLL(str(path))
    sane.sane_m1136_open.argtypes = [ct.c_char_p, ct.POINTER(ct.c_void_p)]
    sane.sane_m1136_get_option_descriptor.argtypes = [ct.c_void_p, WORD]
    sane.sane_m1136_get_option_descriptor.restype = ct.POINTER(Descriptor)
    sane.sane_m1136_control_option.argtypes = [ct.c_void_p, WORD, WORD, ct.c_void_p, ct.POINTER(WORD)]
    sane.sane_m1136_close.argtypes = [ct.c_void_p]
    sane.sane_m1136_close.restype = None
    handle = ct.c_void_p()
    assert sane.sane_m1136_open(b'flatbed', ct.byref(handle)) == GOOD
    try:
        def descriptor(index):
            return sane.sane_m1136_get_option_descriptor(handle, index).contents

        def control(index, action, pointer):
            info = WORD()
            status = sane.sane_m1136_control_option(handle, index, action, pointer, ct.byref(info))
            return status, info.value

        count = WORD()
        assert control(0, GET, ct.byref(count)) == (GOOD, 0)
        options = {descriptor(index).name.decode('ascii'): index for index in range(1, count.value)}

        def set_word(name, value):
            return control(options[name], SET, ct.byref(WORD(value)))

        def set_mode(mode):
            return control(options['mode'], SET, ct.create_string_buffer(mode, 8))

        def resolutions():
            words = descriptor(options['resolution']).constraint
            return [words[index] for index in range(1, words[0]+1)]

        ordinary = [75, 150, 300, 600]
        assert resolutions() == ordinary
        assert set_word('resolution', 1200) == (INVAL, 0)
        near, far = (ticks * 254 * 65536 // 1000 for ticks in (100, 200))
        assert set_word('tl-x', near) == (GOOD, RELOAD_PARAMS)
        assert set_word('tl-y', near) == (GOOD, RELOAD_PARAMS)
        assert set_word('br-x', far) == (GOOD, RELOAD_PARAMS)
        assert set_word('br-y', far+1) == (GOOD, INEXACT | RELOAD_PARAMS)
        assert resolutions() == ordinary
        assert set_word('resolution', 1200) == (INVAL, 0)
        assert set_word('br-y', far) == (GOOD, RELOAD_PARAMS)
        assert resolutions() == ordinary
        assert set_word('resolution', 1200) == (INVAL, 0)

        prep = options['gray-1200-roi']
        assert control(prep, GET, None) == (INVAL, 0)
        assert control(prep, SET, None) == (GOOD, RELOAD_PARAMS | RELOAD_OPTIONS)
        assert resolutions() == ordinary + [1200]
        assert set_word('br-x', far-1) == (GOOD, INEXACT | RELOAD_PARAMS | RELOAD_OPTIONS)
        assert resolutions() == ordinary
        assert set_word('resolution', 1200) == (INVAL, 0)
        assert set_word('br-x', far) == (GOOD, RELOAD_PARAMS | RELOAD_OPTIONS)
        assert set_word('resolution', 1200) == (GOOD, RELOAD_PARAMS)
        assert set_mode(b'Color') == (INVAL, 0)
        assert set_word('preview', 1) == (INVAL, 0)
        assert set_word('br-x', far+1) == (INVAL, 0)
        current = WORD()
        assert control(options['resolution'], GET, ct.byref(current)) == (GOOD, 0) and current.value == 1200
        assert set_word('resolution', 600) == (GOOD, RELOAD_PARAMS)
        assert set_mode(b'Color') == (GOOD, RELOAD_PARAMS | RELOAD_OPTIONS)
        assert resolutions() == ordinary and control(prep, SET, None) == (INVAL, 0)
        assert set_mode(b'Gray') == (GOOD, RELOAD_PARAMS | RELOAD_OPTIONS)
        assert set_word('preview', 1) == (GOOD, RELOAD_PARAMS | RELOAD_OPTIONS)
        assert resolutions() == ordinary and control(prep, SET, None) == (INVAL, 0)
    finally:
        sane.sane_m1136_close(handle)
    print('Direct SANE mode/precision/preview and reload contract passed')


def run(stage, args):
    log = stage / 'worker.log'
    worker = stage / 'worker'
    if args.modeled_maintenance:
        capture = f"""
sys.path.insert(0, {str(ROOT)!r})
from test_scan_sane_1200 import Service1200Test
fixture = Service1200Test()
fixture.setUp()
try:
    fixture.args[:len(sys.argv)-1] = sys.argv[1:]
    sys.stdout.buffer.write(fixture.check_maintenance_scan())
finally:
    fixture.doCleanups()
"""
        pixels = (bytes(range(250)) * 4 + bytes(range(200))) * 1200
    else:
        capture = f"""
size = {PIXEL_BYTES}
pixels = (bytes(range(256)) * ((size+255)//256))[:size]
sys.stdout.buffer.write(struct.pack('>4sIII', b'M113', 1200, 1200, 1) + pixels)
"""
        pixels = (bytes(range(256)) * ((PIXEL_BYTES+255)//256))[:PIXEL_BYTES]
    worker.write_text(f"""#!/usr/bin/python3
import json, struct, sys
with open({str(log)!r}, 'a') as stream:
    print(json.dumps(sys.argv[1:]), file=stream)
assert sys.argv[1:] == {WORKER_ARGS!r}, sys.argv
{capture}
""")
    worker.chmod(0o500)
    (stage / 'dll.conf').write_text('m1136\n')
    library = stage / 'libsane-m1136.so.1'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC', '-shared',
                    '-Wl,-z,defs', '-I', args.sane_include, '-DM1136_SANE_1200_GRAY_ROI=1',
                    f'-DM1136_SANE_WORKER="{worker}"', NATIVE/'sane_m1136.c',
                    NATIVE/'scan_contrast.c', '-o', library], check=True, timeout=120)
    native_negotiation(library)
    env = dict(os.environ, SANE_CONFIG_DIR=str(stage), LD_LIBRARY_PATH=str(stage), LC_ALL='C')
    command = [args.scanimage, '--device-name=m1136:flatbed', '--format=pnm']

    def scan(*options):
        return subprocess.run([*command, *options], env=env, capture_output=True, timeout=30)

    def advertised(*options):
        child = scan(*options, '--help')
        option = re.search(rb'^ +--resolution (.*)$', child.stdout, re.MULTILINE)
        assert child.returncode == 0 and option and b'--gray-1200-roi' in child.stdout, child.stderr
        assert b'invalid option caps' not in child.stderr, child.stderr
        return option[1]

    assert b'1200' not in advertised()
    assert b'1200' in advertised('--gray-1200-roi')
    assert not log.exists()
    negatives = (
        ('resolution before preset', '--resolution=1200', '--gray-1200-roi'),
        ('scanimage buffers manual widths', '-l25.4', '-t25.4', '-x25.4', '-y25.4', '--resolution=1200'),
        ('color', '--mode=Color', '--gray-1200-roi', '--resolution=1200'),
        ('lineart', '--mode=Lineart', '--gray-1200-roi', '--resolution=1200'),
        ('preview before preset', '--preview=yes', '--gray-1200-roi', '--resolution=1200'),
        ('preview after resolution', '--gray-1200-roi', '--resolution=1200', '--preview=yes'),
        ('mode change after resolution', '--gray-1200-roi', '--resolution=1200', '--mode=Color'),
        ('oversized width', '--gray-1200-roi', '--resolution=1200', '-x26'),
        ('inexact width', '--gray-1200-roi', '--resolution=1200', '-x25.401'),
        ('moved origin', '--gray-1200-roi', '--resolution=1200', '-l26'),
    )
    for name, *options in negatives:
        child = scan(*options)
        assert child.returncode and not child.stdout and not log.exists(), (name, child.returncode, child.stderr)
        print(f'{name}: rejected before worker')

    child = scan('--mode=Gray', '--gray-1200-roi', '--resolution=1200')
    assert child.returncode == 0, child.stderr
    header = re.match(rb'P5\n(?:#[^\n]*\n)*1200 1200\n255\n', child.stdout)
    assert header and child.stdout[header.end():] == pixels, child.stdout[:100]
    assert [json.loads(line) for line in log.read_text().splitlines()] == [WORKER_ARGS]
    print(f'Gray fixed-ROI scanimage: one service-profile worker, {len(pixels)} exact pixels')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scanimage', default='scanimage')
    parser.add_argument('--sane-include', type=Path, default=Path('/usr/include'))
    parser.add_argument('--modeled-maintenance', action='store_true',
                        help='run the real Python maintenance planner and verifier against modeled USB')
    with TemporaryDirectory(prefix='m1136-sane-1200-') as directory:
        run(Path(directory), parser.parse_args())
