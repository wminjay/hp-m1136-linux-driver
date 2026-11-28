"""Fixed ordinary-user synthetic C validation; FILES/PINS/RUN_NAME supplied."""
import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys

assert (os.uname().nodename, os.uname().machine, os.getuid(), os.geteuid(), struct.calcsize('P')) == ('printpi', 'armv6l', 1000, 1000, 4)
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd() == '/'
parent = Path('/home/jamie/m1136-driver-builds')
metadata = parent.lstat()
assert stat.S_ISDIR(metadata.st_mode) and (metadata.st_uid, metadata.st_gid, stat.S_IMODE(metadata.st_mode)) == (1000, 1000, 0o700)
work = parent/RUN_NAME
work.mkdir(mode=0o700)
for name, encoded in FILES.items():
    data = base64.b64decode(encoded, validate=True)
    assert hashlib.sha256(data).hexdigest() == PINS[name]
    path = work/name
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(data)
    path.chmod(0o400)
env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'}
records = []


def run(label, args, expected=None):
    result = subprocess.run(list(map(str, args)), stdin=subprocess.DEVNULL, capture_output=True,
                            cwd='/', env=env, close_fds=True, timeout=90)
    (work/(label+'.stdout')).write_bytes(result.stdout)
    (work/(label+'.stderr')).write_bytes(result.stderr)
    records.append(dict(label=label, wait=result.returncode, stdout_sha256=hashlib.sha256(result.stdout).hexdigest()))
    (work/'commands.json').write_text(json.dumps(records, indent=2)+'\n')
    assert result.returncode == 0 and not result.stderr
    if expected is not None:
        assert result.stdout == expected


native = work/'driver_reimplementation/native'
flags = ['/usr/bin/gcc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-march=armv6', '-marm',
         '-mfpu=vfp', '-mfloat-abi=hard', '-I'+str(native)]
run('compile-core', flags+[native/'scanner_acquire.c', work/'test_scanner_acquire.c', '-o', work/'core-fixture'])
run('test-core', [work/'core-fixture'], b'12 native acquisition groups passed; synthetic frames only\n')
stems = ('scanner_acquire', 'scanner_capture_win32', 'scanner_usb_win32', 'twain_core', 'twain_scan_settings', 'twain_dib', 'twain_file', 'twain_bmp', 'twain_file_win32', 'twain_capture_win32')
run('compile-bound', flags+['-DSW_TEST_API', *[native/(stem+'.c') for stem in stems], work/'test_capture_win32.c', '-o', work/'bound-fixture'])
for case in ('normal', 'short-set', 'missing-row', 'pending', 'multiple', 'bad-window'):
    run('bound-'+case, [work/'bound-fixture', case], (case+' bound capture passed; synthetic API only\n').encode())
binaries = {}
for name in ('core-fixture', 'bound-fixture'):
    binary = (work/name).read_bytes()
    assert binary[:5] == b'\x7fELF\x01' and int.from_bytes(binary[18:20], 'little') == 40
    binaries[name] = dict(bytes=len(binary), sha256=hashlib.sha256(binary).hexdigest())
print(json.dumps(dict(result='armv6-acquisition-and-bound-fixtures-passed', directory=str(work),
      core_groups=12, bound_scenarios=6, commands=records, pointer_bytes=4, source_pins=PINS, binaries=binaries,
      synthetic_win32_api=True, pe_executions=0, root_invocations=0, usb_opened=False,
      services_modified=False, physical_scan_executed=False), sort_keys=True), flush=True)
