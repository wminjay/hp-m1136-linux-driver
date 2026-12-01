# SPDX-License-Identifier: GPL-2.0-or-later
"""Seal and verify the ordinary-owned inputs for one explicit strip capture."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from driver_reimplementation.scanner_capture_profile import STRIP_CONFIGURATIONS_1200
from tools.scan_capture_package import DRIVER_MODULES, encoded, need, read, sha256_pin


SCHEMA = 'm1136-strip-capture-package-v1'
PACKAGE_PARENT = Path('/home/jamie/m1136-driver-builds')
PACKAGE_IDS = (1000, 1000)
DEVICE_LOCK = '/var/lib/m1136-independent/usb.lease'
TEMPLATE_PIN = '9262d357bdc0334036ba282c843fa77c93a2c67bb3f216b10d7ba98e9ea358ac'
STAMP = r'[0-9]{8}-[0-9]{6}-[0-9a-f]{6}'
MAX_FILE_BYTES = 1_000_000
LIBRARY = 'libscan_usb_linux.so'
SOURCES = tuple('driver_reimplementation/' + name + '.py' for name in (*DRIVER_MODULES, 'scanner_configure')) + (
    'tools/print_first_page_issue.py',
    'tools/scan_capture_once.py',
    'tools/scan_capture_package.py',
    'tools/scan_capture_verify.py',
    'tools/scan_configure_verify.py',
    'tools/scan_sane_1200.py',
    'tools/scan_strip_once.py',
    'tools/scan_strip_package.py',
    'tools/scan_strip_verify.py',
)
FILES = (*SOURCES, 'template.bin', LIBRARY)
PROFILES = {strip.capture: strip for strip in STRIP_CONFIGURATIONS_1200.values()}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def plans(template, profile):
    """Construct both plans using the driver, before staging any package."""
    from driver_reimplementation.scanner_capture_run import plan
    from driver_reimplementation.scanner_settings import ScanRect

    need(type(template) is bytes and len(template) == 100 and digest(template) == TEMPLATE_PIN,
         'independently retained GET6 template')
    need(type(profile) is str and profile in PROFILES, 'explicit strip acquisition profile')
    strip = PROFILES[profile]
    rect = ScanRect(*strip.rect)
    return {stage: plan(template, rect, mode=strip.mode, dpi=1200, profile=name)
            for stage, name in (('qualification', strip.configuration), ('capture', strip.capture))}


def validate_plan(plan):
    """Check the exact phase plans without importing a child capture module."""
    need(type(plan) is dict and set(plan) == {'address', 'output_name', 'library_sha256', 'library_bytes',
                                             'qualification', 'capture'}, 'fixed strip plan fields')
    need(type(plan['address']) is int and 1 <= plan['address'] <= 127 and
         type(plan['output_name']) is str and re.fullmatch('scan-strip-run-' + STAMP, plan['output_name']),
         'fixed strip address and output')
    need(sha256_pin(plan['library_sha256']) and type(plan['library_bytes']) is int and
         0 < plan['library_bytes'] <= MAX_FILE_BYTES, 'reviewed strip native library')
    phase = plan['capture']
    need(type(phase) is dict and type(phase.get('profile')) is str and phase['profile'] in PROFILES,
         'fixed strip capture plan')
    strip = PROFILES[phase['profile']]
    schema = 'm1136-one-rgb-scan-v1' if strip.mode == 'RGB8' else 'm1136-one-gray-scan-v1'
    exact = dict(schema=schema, template_sha256=TEMPLATE_PIN, settings_sha256=strip.set_sha256,
                 source='Flatbed', mode=strip.mode, resolution_dpi=1200, rect=list(strip.rect),
                 expected_rows=None, expected_width=None, physical_roi_verified=False,
                 automatic_retry=False, profile=strip.capture)
    need(encoded(phase) == encoded(exact) and
         encoded(plan['qualification']) == encoded(dict(exact, profile=strip.configuration)),
         'sealed qualification and acquisition must share the exact RGB8 or Gray8 strip SET')
    return strip


def describe(files, plan):
    """Reconstruct the manifest from local sources and an independent native pin."""
    validate_plan(plan)
    need(set(files) == set(FILES) - {LIBRARY}, 'fixed strip source and template inventory')
    need(all(type(data) is bytes and 0 < len(data) <= MAX_FILE_BYTES for data in files.values()),
         'bounded strip package files')
    need(len(files['template.bin']) == 100 and digest(files['template.bin']) == TEMPLATE_PIN,
         'sealed GET6 template bytes')
    result = {name: dict(bytes=len(data), sha256=digest(data), mode=0o400)
              for name, data in files.items()}
    result[LIBRARY] = dict(bytes=plan['library_bytes'], sha256=plan['library_sha256'], mode=0o500)
    return encoded(dict(schema=SCHEMA, plan=plan, files=result))


def manifest(files, plan):
    need(set(files) == set(FILES), 'fixed strip package inventory')
    raw = describe({name: data for name, data in files.items() if name != LIBRARY}, plan)
    library = files[LIBRARY]
    need(type(library) is bytes and len(library) == plan['library_bytes'] and
         digest(library) == plan['library_sha256'], 'sealed native library bytes')
    return raw


def _directory(path, prefix):
    path = Path(path)
    need(path.parent == PACKAGE_PARENT and re.fullmatch(prefix + STAMP, path.name)
         and path.resolve(strict=True) == path, 'fixed strip package path')
    return path


def _directory_metadata(fd, ids):
    meta = os.fstat(fd)
    need((meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode)) == (*ids, 0o700),
         'private strip package directory')
    return meta.st_dev, meta.st_ino, meta.st_mtime_ns, meta.st_ctime_ns


def read_verified(directory, pin, *, allow_control=False):
    """Read only the fixed, pinned ordinary files from the opened package directory."""
    path = _directory(directory, 'scan-strip-package-')
    need(sha256_pin(pin), 'independent strip package pin')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    with ExitStack() as stack:
        root = os.open(path, flags)
        stack.callback(os.close, root)
        before = _directory_metadata(root, PACKAGE_IDS)
        raw = read(root, 'package.json', 65536, 0o400, owner=PACKAGE_IDS[0], group=PACKAGE_IDS[1])
        need(digest(raw) == pin, 'independently pinned strip package')
        value = json.loads(raw)
        need(type(value) is dict and set(value) == {'schema', 'plan', 'files'} and value['schema'] == SCHEMA and
             type(value['files']) is dict and set(value['files']) == set(FILES), 'sealed strip manifest schema')
        validate_plan(value['plan'])
        need(path.name.removeprefix('scan-strip-package-') == value['plan']['output_name'].removeprefix('scan-strip-run-'),
             'package and output identity differ')
        files = {}
        for name in FILES:
            mode = 0o500 if name == LIBRARY else 0o400
            files[name] = read(root, name, MAX_FILE_BYTES, mode, owner=PACKAGE_IDS[0], group=PACKAGE_IDS[1])
        need(manifest(files, value['plan']) == raw, 'canonical strip package and file pins')
        inventory = {name.split('/')[0] for name in FILES} | {'package.json'}
        if allow_control:
            inventory.add('root-control')
            control = os.open('root-control', flags, dir_fd=root)
            stack.callback(os.close, control)
            _directory_metadata(control, (0, 0))
        need(set(os.listdir(root)) == inventory, 'unexpected strip package entry')
        for parent in ('tools', 'driver_reimplementation'):
            fd = os.open(parent, flags, dir_fd=root)
            stack.callback(os.close, fd)
            _directory_metadata(fd, PACKAGE_IDS)
            names = {name.split('/')[1] for name in SOURCES if name.startswith(parent + '/')}
            need(set(os.listdir(fd)) == names, 'unexpected strip package source entry')
        need(_directory_metadata(root, PACKAGE_IDS) == before, 'strip package changed while reading')
    return value, files


def verify(directory, pin, *, allow_control=False):
    return read_verified(directory, pin, allow_control=allow_control)[0]


def child_arguments(directory, plan):
    strip = validate_plan(plan)
    directory = _directory(directory, 'scan-strip-package-')
    need(directory.name.removeprefix('scan-strip-package-') == plan['output_name'].removeprefix('scan-strip-run-'),
         'package and output identity differ')
    return ['--template', str(directory / 'template.bin'), '--template-sha256', TEMPLATE_PIN,
            '--library', str(directory / LIBRARY), '--library-sha256', plan['library_sha256'],
            '--address', str(plan['address']), '--device-lock', DEVICE_LOCK,
            '--output', str(directory.parent / plan['output_name']), '--profile', strip.capture]
