# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated ordinary Pi package staging, supplied with fixed inputs by its caller."""
import base64
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory


def prepare(parent, run_name, source_files, model_files, native, plan, suite, *, read_only_identity, model_test):
    """Stage private files and validate models, without invoking the strip child live."""
    from tools import scan_strip_package as package
    from tools.scan_capture_package import need, read

    need(parent == package.PACKAGE_PARENT and re.fullmatch('scan-strip-package-' + package.STAMP, run_name) and
         run_name.removeprefix('scan-strip-package-') == plan['output_name'].removeprefix('scan-strip-run-'),
         'fixed ordinary strip staging path')
    parent_info = parent.lstat()
    need(stat.S_ISDIR(parent_info.st_mode) and parent.resolve(strict=True) == parent and
         (parent_info.st_uid, parent_info.st_gid) == package.PACKAGE_IDS and not parent_info.st_mode & 0o022,
         'private strip package parent')
    needed = set(package.FILES) - {package.LIBRARY}
    need(set(source_files) == needed and set(model_files).isdisjoint(needed | {package.LIBRARY, 'package.json'}),
         'fixed strip staging files')
    description = package.describe(source_files, plan)
    pin = package.digest(description)
    native = Path(native)
    need(native.parent == parent and re.fullmatch('scan-settings-' + package.STAMP, native.name) and
         native.resolve(strict=True) == native, 'reviewed native build directory')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open(native, flags)
    try:
        meta = os.fstat(fd)
        need((meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode)) == (*package.PACKAGE_IDS, 0o700),
             'private native build directory')
        library = read(fd, package.LIBRARY, package.MAX_FILE_BYTES, 0o500,
                       owner=package.PACKAGE_IDS[0], group=package.PACKAGE_IDS[1])
    finally:
        os.close(fd)

    files = {**source_files, package.LIBRARY: library}
    need(package.manifest(files, plan) == description, 'native package bytes match independent pin')
    read_only_identity(plan['address'])

    def write_tree(root, tree):
        for name, data in tree.items():
            parts = name.split('/')
            need(1 <= len(parts) <= 2 and all(part and part not in ('.', '..') for part in parts),
                 'fixed strip staging leaf')
            path = root / name
            path.parent.mkdir(mode=0o700, exist_ok=True)
            with path.open('xb') as stream:
                stream.write(data)
                stream.flush()
                os.fchmod(stream.fileno(), 0o500 if name == package.LIBRARY else 0o400)
                os.fsync(stream.fileno())
        for directory in (root / 'tools', root / 'driver_reimplementation', root):
            fd = os.open(directory, flags)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)

    with TemporaryDirectory(prefix='scan-strip-model-', dir=parent) as temporary:
        model = Path(temporary)
        # Models must use only staged source. Omit the real native library.
        write_tree(model, {**source_files, **model_files})
        tests = model_test(model, suite)
        need(tests == dict(tests=suite[1], success=True, skips=0), 'exact isolated strip model suite')
    read_only_identity(plan['address'])
    work = parent / run_name
    work.mkdir(mode=0o700)
    write_tree(work, {**files, 'package.json': description})
    fd = os.open(parent, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    package.verify(work, pin)
    return dict(stage='strip-capture-prepared', directory=str(work), package_sha256=pin, plan=plan, model_tests=tests,
                root_invocations=0, services_modified=False, native_library_loaded=False, usb_opened=False,
                scan_started=False, execution_consumed=False)


def run_models(model, suite):
    modules, count = suite
    program = (
        'import json,sys,unittest;sys.path.insert(0,' + repr(str(model)) + ');'
        'r=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames(' +
        repr(modules) + '));print(json.dumps(dict(tests=r.testsRun,success=r.wasSuccessful(),skips=len(r.skipped))));'
        'raise SystemExit(not r.wasSuccessful() or r.testsRun!=' + str(count) + ' or bool(r.skipped))')
    child = subprocess.run(('/usr/bin/python3.11', '-I', '-S', '-B', '-c', program),
                           cwd='/', env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'},
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=900, check=False)
    if child.returncode:
        raise ValueError('isolated strip model suite failed: ' + child.stderr[-4096:].decode('ascii', 'replace'))
    return json.loads(child.stdout)


def staged_main(inputs):
    if (os.uname().nodename, os.uname().machine, os.getuid(), os.geteuid(), struct.calcsize('P')) != (
            'printpi', 'armv6l', 1000, 1000, 4) or not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
        raise PermissionError('fixed ordinary Pi staging process')
    os.umask(0o077)
    files = {name: base64.b64decode(value, validate=True) for name, value in inputs['files'].items()}
    model = {name: base64.b64decode(value, validate=True) for name, value in inputs['model'].items()}
    # These package modules are trusted local source sent through the fixed ordinary SSH
    # connection. No root launcher is carried into this preparation path.
    with TemporaryDirectory(prefix='scan-strip-preparer-') as temporary:
        workspace = Path(temporary)
        for name, data in files.items():
            parts = name.split('/')
            if len(parts) != 2 or parts[0] not in ('driver_reimplementation', 'tools') or not parts[1].endswith('.py'):
                continue
            target = workspace / name
            target.parent.mkdir(mode=0o700, exist_ok=True)
            target.write_bytes(data)
        sys.path.insert(0, temporary)
        from tools.scan_capture_once import require_scanner_identity
        from tools.scan_strip_package import PACKAGE_PARENT
        result = prepare(PACKAGE_PARENT, inputs['run_name'], files, model, inputs['native_directory'],
                         inputs['plan'], inputs['model_suite'], read_only_identity=require_scanner_identity,
                         model_test=run_models)
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == '__main__':
    staged_main(INPUTS)
