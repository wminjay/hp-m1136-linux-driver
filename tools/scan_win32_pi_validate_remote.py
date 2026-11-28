"""Fixed ordinary-user native fixture; FILES/PINS/RUN_NAME supplied by host."""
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
args = ['/usr/bin/gcc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-DSW_TEST_API',
        '-march=armv6', '-marm', '-mfpu=vfp', '-mfloat-abi=hard',
        '-I'+str(work/'driver_reimplementation/native'),
        str(work/'driver_reimplementation/native/scanner_usb_win32.c'), str(work/'test_scanner_win32.c'),
        '-o', str(work/'transport-fixture')]
env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'}
compiled = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, cwd='/', env=env, close_fds=True, timeout=90)
(work/'compile.stdout').write_bytes(compiled.stdout)
(work/'compile.stderr').write_bytes(compiled.stderr)
assert compiled.returncode == 0 and not compiled.stderr
tested = subprocess.run([str(work/'transport-fixture')], stdin=subprocess.DEVNULL, capture_output=True,
                        cwd='/', env=env, close_fds=True, timeout=30)
(work/'fixture.stdout').write_bytes(tested.stdout)
(work/'fixture.stderr').write_bytes(tested.stderr)
assert tested.returncode == 0 and not tested.stderr and tested.stdout == b'16 Win32 scanner groups passed; synthetic API only\n'
binary = (work/'transport-fixture').read_bytes()
assert binary[:5] == b'\x7fELF\x01' and int.from_bytes(binary[18:20], 'little') == 40
print(json.dumps(dict(result='armv6-native-scanner-fixture-passed', groups=16, compile_wait=compiled.returncode,
      fixture_wait=tested.returncode, directory=str(work), pointer_bytes=4, source_pins=PINS,
      binary_bytes=len(binary), binary_sha256=hashlib.sha256(binary).hexdigest(),
      stdout_sha256=hashlib.sha256(tested.stdout).hexdigest(), synthetic_win32_api=True,
      pe_executions=0, root_invocations=0, usb_opened=False, services_modified=False), sort_keys=True), flush=True)
