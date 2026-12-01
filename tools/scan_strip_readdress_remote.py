# SPDX-License-Identifier: GPL-2.0-or-later
"""Re-address one previously sealed strip package as the ordinary Pi account."""
from contextlib import ExitStack
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
from tempfile import TemporaryDirectory


PARENT = Path('/home/jamie/m1136-driver-builds')
PACKAGE_NAME = r'scan-strip-package-([0-9]{8}-[0-9]{6}-[0-9a-f]{6})'
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
FILE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC


def _connection(facts):
    boot, node, port = facts
    if (type(boot) is not str or not re.fullmatch('[0-9a-f]{32}', boot) or
            not all(type(parts) in (tuple, list) and len(parts) == size and
                    all(type(item) is int and item >= 0 for item in parts)
                    for parts, size in ((node, 3), (port, 2)))):
        raise ValueError('Exact USB connection identity required')
    return boot, tuple(node), tuple(port)


def readdress(previous_directory, previous_pin, plan, run_name, files, *, read_only_identity):
    """Copy only validated bytes. The new manifest is published after both identity checks."""
    from tools import scan_strip_package as package

    package.validate_plan(plan)
    needed = set(package.FILES) - {package.LIBRARY}
    package.need(set(files) == needed, 'Fixed strip readdressing source inventory')
    previous, verified = package.read_verified(previous_directory, previous_pin)
    package.need(all(files[name] == verified[name] for name in needed), 'Original strip package source bytes changed')
    original = previous['plan']
    prefix = re.fullmatch(PACKAGE_NAME, run_name)
    package.need(prefix and run_name != Path(previous_directory).name and
                 plan['output_name'] == 'scan-strip-run-' + prefix[1], 'New strip package and output suffix required')
    package.need(plan['address'] != original['address'] and package.encoded(plan) == package.encoded(
        dict(original, address=plan['address'], output_name=plan['output_name'])),
        'Readdressing changes only the USB address and output name')

    parent = package.PACKAGE_PARENT
    work = parent / run_name
    manifest = package.manifest(verified, plan)
    pin = package.digest(manifest)
    package.need(pin != previous_pin, 'Distinct strip package seal required')
    with ExitStack() as stack:
        def directory(name, *, relative=None):
            fd = os.open(name, DIR_FLAGS, dir_fd=relative)
            stack.callback(os.close, fd)
            return fd

        def put(parent_fd, name, data, mode):
            fd = os.open(name, FILE_FLAGS, 0o600, dir_fd=parent_fd)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(data)
                stream.flush()
                os.fchmod(stream.fileno(), mode)
                os.fsync(stream.fileno())

        parent_fd = directory(parent)
        meta = os.fstat(parent_fd)

        def recheck_parent():
            now = parent.lstat()
            package.need(os.path.samestat(meta, now) and parent.resolve(strict=True) == parent and
                         stat.S_ISDIR(now.st_mode) and (now.st_uid, now.st_gid) == package.PACKAGE_IDS and
                         not now.st_mode & 0o022, 'Fixed ordinary strip package parent changed')

        def new_output():
            try:
                os.stat(plan['output_name'], dir_fd=parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                return
            raise FileExistsError('New strip output path required')

        recheck_parent()
        new_output()
        identity = _connection(read_only_identity(plan['address']))
        os.mkdir(work.name, 0o700, dir_fd=parent_fd)
        root = directory(work.name, relative=parent_fd)
        children = {}
        for name in ('driver_reimplementation', 'tools'):
            os.mkdir(name, 0o700, dir_fd=root)
            children[name] = directory(name, relative=root)
        for name, data in verified.items():
            components = name.split('/')
            target = children[components[0]] if len(components) == 2 else root
            put(target, components[-1], data, 0o500 if name == package.LIBRARY else 0o400)
        for fd in children.values():
            os.fsync(fd)
        package.need(_connection(read_only_identity(plan['address'])) == identity, 'USB connection changed during staging')
        recheck_parent()
        new_output()
        package.need(os.path.samestat(os.fstat(root), os.stat(work.name, dir_fd=parent_fd, follow_symlinks=False)),
                     'New strip package directory changed')
        put(root, 'package.json', manifest, 0o400)
        os.fsync(root)
        os.fsync(parent_fd)
        package.verify(work, pin)
        recheck_parent()
    return dict(stage='strip-capture-readdressed', directory=str(work), package_sha256=pin,
                plan=plan, previous_package_sha256=previous_pin,
                connection=[identity[0], list(identity[1]), list(identity[2])],
                root_invocations=0, services_modified=False, native_library_loaded=False, usb_opened=False,
                scan_started=False, execution_consumed=False, model_tests_run=0)


def _bootstrap_sources(previous_directory, previous_pin, supplied):
    """Authenticate incoming Python bytes with the old seal before importing them."""
    path = Path(previous_directory)
    if (path.parent != PARENT or not re.fullmatch(PACKAGE_NAME, path.name) or path.resolve(strict=True) != path
            or type(previous_pin) is not str or not re.fullmatch('[0-9a-f]{64}', previous_pin)
            or type(supplied) is not dict or not 1 <= len(supplied) <= 64):
        raise ValueError('Fixed independently sealed prior strip package required')
    fd = os.open(path, DIR_FLAGS)
    try:
        manifest = os.open('package.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
        try:
            info = os.fstat(manifest)
            if (not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= 65536 or
                    (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink) != (1000, 1000, 0o400, 1)):
                raise ValueError('Private previous strip manifest required')
            raw = os.pread(manifest, 65537, 0)
        finally:
            os.close(manifest)
    finally:
        os.close(fd)
    if hashlib.sha256(raw).hexdigest() != previous_pin:
        raise ValueError('Previous strip manifest pin changed')
    row = json.loads(raw)
    facts = row['files']
    if row.get('schema') != 'm1136-strip-capture-package-v1' or set(supplied) != set(facts) - {'libscan_usb_linux.so'}:
        raise ValueError('Fixed strip bootstrap source inventory')
    files = {}
    for name, value in supplied.items():
        if ((name != 'template.bin' and not re.fullmatch(r'(?:tools|driver_reimplementation)/[a-z0-9_]+\.py', name))
                or type(value) is not str or not 0 < len(value) <= 1_333_336):
            raise ValueError('Bounded prior source leaf required')
        data = base64.b64decode(value, validate=True)
        if facts[name] != dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), mode=0o400):
            raise ValueError('Prior strip bootstrap source hash changed')
        files[name] = data
    return files


def staged_main(inputs):
    host = os.uname()
    if ((host.sysname, host.nodename, host.machine, os.getuid(), os.geteuid(), os.getgid(), os.getegid(),
         struct.calcsize('P')) != ('Linux', 'printpi', 'armv6l', 1000, 1000, 1000, 1000, 4)
            or not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode)):
        raise PermissionError('Fixed ordinary Pi readdressing process required')
    if set(inputs) != {'previous_directory', 'previous_pin', 'plan', 'run_name', 'files'}:
        raise ValueError('Fixed strip readdressing inputs required')
    os.umask(0o077)
    files = _bootstrap_sources(inputs['previous_directory'], inputs['previous_pin'], inputs['files'])
    with TemporaryDirectory(prefix='scan-strip-readdress-') as temporary:
        workspace = Path(temporary)
        for name, data in files.items():
            if name.endswith('.py'):
                target = workspace / name
                target.parent.mkdir(mode=0o700, exist_ok=True)
                target.write_bytes(data)
        (workspace / 'tools' / '__init__.py').write_bytes(b'')
        sys.path.insert(0, temporary)
        from tools.scan_capture_package import encoded
        from tools.scan_sane_1200 import connection
        row = readdress(inputs['previous_directory'], inputs['previous_pin'], inputs['plan'], inputs['run_name'],
                        files, read_only_identity=connection)
    sys.stdout.buffer.write(encoded(row))
    sys.stdout.buffer.flush()


if __name__ == '__main__':
    staged_main(INPUTS)
