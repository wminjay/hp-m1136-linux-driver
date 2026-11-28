"""Fixed Pi test payload. FILES and RUN_NAME are supplied by the local runner.

Compiles a readiness fixture linked to the installed libusb dependencies. No
libusb API, project backend, registry, service or device operation is invoked.
"""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import resource
import stat
import struct
import subprocess
import sys
import tempfile
import unittest


def need(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


u = os.uname()
need((u.sysname, u.nodename, u.release, u.machine, os.getuid(), os.geteuid(), struct.calcsize('P')) ==
     ('Linux', 'printpi', '6.12.109+rpt-rpi-v6', 'armv6l', 1000, 1000, 4), 'unexpected test host')
need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd() == '/', 'interpreter profile')
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
parent = Path('/home/jamie/m1136-driver-builds')
need(parent.resolve(strict=True) == parent and parent.stat().st_uid == 1000 and
     not parent.stat().st_mode & 0o022, 'private build parent')
need(RUN_NAME.startswith('runtime-text-') and '/' not in RUN_NAME and len(RUN_NAME) <= 80, 'test directory name')
work = parent / RUN_NAME
work.mkdir(mode=0o700)  # existing/unknown attempts never reused
os.chdir(work)
names = {'driver_reimplementation/print_runtime_text.py', 'tools/test_print_runtime_text.py',
         'tools/test_print_runtime_text_child.c'}
need(set(FILES) == names, 'source allowlist')
for directory in ('driver_reimplementation', 'tools'):
    (work / directory).mkdir(mode=0o700)
    (work / directory / '__init__.py').touch(mode=0o600, exist_ok=False)
for name, encoded in FILES.items():
    with (work / name).open('xb') as stream:
        stream.write(base64.b64decode(encoded, validate=True))
sys.path.insert(0, str(work))
from driver_reimplementation import print_runtime_text as rt

test_output = io.StringIO()
tests = unittest.TextTestRunner(stream=test_output, verbosity=2).run(
    unittest.defaultTestLoader.loadTestsFromName('tools.test_print_runtime_text'))
(work / 'unit-tests.txt').write_text(test_output.getvalue())
print(json.dumps(dict(stage='unit-tests', tests=tests.testsRun, success=tests.wasSuccessful())), flush=True)
need(tests.wasSuccessful(), 'remote data tests failed: ' + test_output.getvalue())

control = Path('/etc/ld.so.preload')
preload = control.read_bytes()
need(sha(preload) == 'c9e8d08ca797596f66cf389983cc0a630f2a9332c41922635eaadad24154268a', 'preload changed')
library_pins = {
    'ld-linux-armhf.so.3': 'ff87e5bd53fecc164dc499c5bccdef960b9c057f30ad0a601378c8bbdb9afca7',
    'libarmmem-v6l.so': 'aab4f3f21955a90103056c5c9fe09685fe4d81320fa8a5b62d279c5135d7cc8d',
    'libc.so.6': '431c4b437fefaee3f5bd149cd57cabd5742fbeffc45a1ae018c40301b7feaff9',
    'libpthread.so.0': 'f768540fa394a483922fe984bc0434968c88200b57dda6e7e38c2785c76e396e',
    'libudev.so.1.7.5': '8e40965f3b82407f3ccf176c949a7a104a8446d22ac3592f8ce8a1ed987ee4c7',
    'libusb-1.0.so.0.3.0': '3d8f27a2e7fcf3ea3ada5ddc18b89912490d704a43eb89b3ae2691a22a1059ba',
}
# Validate all fixed libraries before executing either fixture. They are never
# selected by names found in /proc or by the contents of ld.so.preload.
library_specs = []
for leaf, pin in library_pins.items():
    path = Path('/usr/lib/arm-linux-gnueabihf') / leaf
    s = path.lstat()
    need(path.resolve(strict=True) == path and stat.S_ISREG(s.st_mode) and s.st_uid == 0 and
         stat.S_IMODE(s.st_mode) in (0o644, 0o755) and sha(path.read_bytes()) == pin, 'library pin: ' + leaf)
    library_specs.append(rt.FileSpec(str(path), s.st_size, pin, 0, stat.S_IMODE(s.st_mode)))

exe = work / 'runtime-text-fixture'
command = ['/usr/bin/cc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-march=armv6', '-marm',
           '-mfpu=vfp', '-mfloat-abi=hard', str(work / 'tools/test_print_runtime_text_child.c'),
           '-Wl,-z,now', '-Wl,--no-as-needed', '-lusb-1.0', '-Wl,--as-needed', '-o', str(exe)]
compiled = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env={'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'})
(work / 'compile.stdout').write_bytes(compiled.stdout)
(work / 'compile.stderr').write_bytes(compiled.stderr)
need(compiled.returncode == 0 and compiled.stdout == compiled.stderr == b'', 'fixture compilation')
exe.chmod(0o500)
raw = exe.read_bytes()
specs = (rt.FileSpec(str(exe), len(raw), sha(raw), 1000, 0o500), *library_specs)
rt.elf_segments(raw)
print(json.dumps(dict(stage='compiled', fixture_sha256=sha(raw), bytes=len(raw), library_count=len(library_specs))), flush=True)


def exercise(scenario):
    report = dict(scenario=scenario, fixture_sha256=sha(raw), expected_files=len(specs))
    with tempfile.TemporaryFile() as errors:
        child = subprocess.Popen([str(exe), scenario], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
                                 close_fds=True, env={'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'})
        try:
            need(os.read(child.stdout.fileno(), 7) == b'READY\n', 'fixture readiness')
            before = Path('/proc', str(child.pid), 'maps').read_bytes()
            report['maps_before_sha256'] = sha(before)
            try:
                report['measurement'] = rt.observe_child_text(child, specs, executable=str(exe))
            except rt.RuntimeTextFault as exc:
                report['measurement_refused'] = str(exc)
            after = Path('/proc', str(child.pid), 'maps').read_bytes()
            report['maps_after_sha256'] = sha(after)
            report['maps_unchanged'] = before == after
            need(before == after and exe.read_bytes() == raw, 'fixture mapping/file changed during observation')
        finally:
            # Release only this no-device fixture and obtain the actual wait.
            child.stdin.close()
            report['child_wait'] = child.wait()
            tail = child.stdout.read(1025)
            child.stdout.close()
            errors.seek(0)
            stderr = errors.read(4097)
            report['stdout_tail_bytes'] = len(tail)
            report['stderr_bytes'] = len(stderr)
        need(report['child_wait'] == 0 and tail == stderr == b'', 'fixture termination')
    need(control.read_bytes() == preload, 'preload changed during test')
    if scenario == 'normal':
        need('measurement' in report and len(report['measurement']['files']) == len(specs),
             'normal text measurement failed: ' + report.get('measurement_refused', 'missing result'))
    else:
        need(report.get('measurement_refused') == 'mapped executable bytes differ', 'private code mutation was not detected')
    return report


results = []
for scenario in ('normal', 'changed'):
    result = exercise(scenario)
    results.append(result)
    print(json.dumps(dict(stage='case-result', **result), sort_keys=True), flush=True)
(work / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
print(json.dumps(dict(stage='complete', normal_and_mutation_passed=True, product_backend_executions=0,
                      libusb_api_calls=0, usb_opened=False, print_attempt_created=False, service_operations=0)), flush=True)
