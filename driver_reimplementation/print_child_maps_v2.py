# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline DATA model for the fixed B1 fake image in the historical B2 namespace.

No PID, filesystem access, policy selection, controller hook or execution.
The five facts represent measurements a trusted collector would have to make;
matching caller-supplied data proves neither provenance nor authorization.
The historical backend name is a literal for fixtures, not a reusable run root.
"""
from dataclasses import dataclass
import hashlib
import os
import re
import stat

from . import print_child_maps as v1
from .print_transaction import _integer, _require

PROFILE = 'linux-arm32-fixed-fake-maps-data-v2'
IMAGE = '/home/jamie/m1136-driver-builds/gate-b2-20261118-151327/registry/parent-artifacts/backend'
DSO = '/usr/lib/arm-linux-gnueabihf/libarmmem-v6l.so'
CONFIG = '/etc/ld.so.preload'
# (path, size, sha256, uid, st_mode); config is measured but must NOT be mapped.
_FILES = ((IMAGE, 43824, 'c2dfa805419667a91051b134fae83acc7a489fef7cbdc11679cf95314dc7fb68', 1000, stat.S_IFREG | 0o500),
          *((p, size, pin, 0, stat.S_IFREG | 0o755) for p, (size, pin) in v1.RUNTIME_FILES.items()),
          (DSO, 9512, 'aab4f3f21955a90103056c5c9fe09685fe4d81320fa8a5b62d279c5135d7cc8d', 0, stat.S_IFREG | 0o644),
          (CONFIG, 54, 'c9e8d08ca797596f66cf389983cc0a630f2a9332c41922635eaadad24154268a', 0, stat.S_IFREG | 0o644))
# Relative start, length, file offset (all in 4 KiB pages), literal permissions.
_DSO_ROWS = ((0, 2, 0, b'r-xp'), (2, 15, 2, b'---p'),
             (17, 1, 1, b'r--p'), (18, 1, 2, b'rw-p'))
_ROW = re.compile(rb'([0-9a-f]{1,8})-([0-9a-f]{1,8}) ([r-][w-][x-][ps]) ([0-9a-f]{1,16}) ([0-9a-f]{1,8}):([0-9a-f]{1,8}) ([0-9]{1,20})(?: +([^\n]*))?')


@dataclass(frozen=True)
class FileFact:
    path: str
    size: int
    sha256: str
    uid: int
    mode: int
    major: int
    minor: int
    inode: int


# Separate, never-used observation namespace. Not an execution policy.
OBSERVER_IMAGE = '/home/jamie/m1136-driver-builds/gate-observe-v2-20261119-135649/registry/parent-artifacts/backend'
_OBSERVER_FILES = ((OBSERVER_IMAGE, *_FILES[0][1:]), *_FILES[1:])


def _inventory(files, observer):
    return _bound_roles(files, _OBSERVER_FILES if observer else _FILES)


def _bound_roles(files, spec):
    _require(type(files) is tuple and len(files) == len(spec) == 5, 'Five ordered file observations required')
    roles = []
    ids = set()
    for f, fixed in zip(files, spec, strict=True):
        _require(type(f) is FileFact and type(f.path) is str and type(f.sha256) is str
                 and all(type(v) is int for v in (f.size, f.uid, f.mode)) and
                 (f.path, f.size, f.sha256, f.uid, f.mode) == fixed, 'Fixed file observation differs')
        # Limited single-board data profile. Keep major/minor separate on the
        # wire: numeric Linux dev_t is not directly portable to Darwin v1.
        _integer(f.major, 0, 255); _integer(f.minor, 0, 255); _integer(f.inode, 1, 2**64-1)
        ident = (f.major, f.minor, f.inode)
        _require(ident not in ids and ident[:2] != (0, 0), 'Distinct real file identities required')
        ids.add(ident)
        device = os.makedev(f.major, f.minor)
        _require((os.major(device), os.minor(device)) == ident[:2], 'Device encoding not representable')
        roles.append(v1.MappedFile(f.path, device, f.inode, f.size))
    return tuple(roles[:3])


def assess_fixed_maps(data, files):
    """Check every row, returning only selected facts. Never a GO decision."""
    return _assess(data, files, observer=False)


def assess_observer_maps(data, files):
    """Distinct fixed namespace for an observation only; no path substitution."""
    return _assess(data, files, observer=True)


def _assess(data, files, *, observer):
    return _assess_rows(data, files, _inventory(files, observer), 'linux-arm32-observe-only-maps-v2' if observer else PROFILE)


def _assess_rows(data, files, baseline, profile):
    _require(type(data) is bytes and 0 < len(data) <= v1.MAX_MAPS and data.endswith(b'\n'), 'Maps byte/EOF bound')
    lines = data[:-1].split(b'\n')
    _require(len(lines) <= v1.MAX_LINES, 'Maps row count')
    previous = sig = vectors = stack = dso_count = 0
    base = None
    ordinary = []
    for line in lines:
        m = _ROW.fullmatch(line) if 0 < len(line) <= v1.MAX_LINE else None
        _require(m is not None, 'Maps row grammar or size')
        lo, hi, perms, off, maj, minor, ino, path = m.groups()
        lo, hi, off = (int(v, 16) for v in (lo, hi, off))
        identity = (int(maj, 16), int(minor, 16), int(ino))
        # Global order also catches overlaps spanning special and ordinary rows.
        _require(0 < lo < hi and previous <= lo and not any(v % v1.PAGE for v in (lo, hi, off)), 'Global map order/alignment')
        previous = hi
        if path == DSO.encode('ascii'):
            f = files[3]
            _require(identity == (f.major, f.minor, f.inode) and dso_count < len(_DSO_ROWS), 'Fixed DSO identity/count')
            if base is None:
                base = lo
            shape = ((lo-base)//v1.PAGE, (hi-lo)//v1.PAGE, off//v1.PAGE, perms)
            _require(shape == _DSO_ROWS[dso_count], 'Fixed DSO layout differs')
            dso_count += 1
        elif path == b'[sigpage]':
            _require(sig == 0 and identity == (0,0,0) and off == 0 and hi-lo == v1.PAGE and perms == b'r-xp', 'ARM sigpage shape')
            sig += 1
        else:
            # Only these two additions bypass v1, and only after exact checks.
            # No replacing a file with an anonymous row or truncating its gap.
            ordinary.append(line)
            if path == b'[vectors]':
                _require(perms == b'r-xp', 'Observed vectors permissions required')
                vectors += 1
            elif path == b'[stack]':
                stack += 1
            else:
                _require(path not in (b'[vdso]', b'[vvar]'), 'Outside fixed ARM environment')
    _require((dso_count, sig, vectors, stack) == (4, 1, 1, 1), 'Missing or duplicate fixed mapping')
    # The unchanged three-role parser checks all remaining rows, including
    # permissions, rounded EOF, special identities, missing header/text etc.
    legacy = v1.assess_maps(b'\n'.join(ordinary) + b'\n', baseline)
    return dict(profile=profile, maps_sha256=hashlib.sha256(data).hexdigest(), mapping_count=len(lines),
                file_mapping_counts=(*legacy['file_mapping_counts'], dso_count), sigpage_count=sig,
                preload_file_observation_matched=True, mapped_memory_verified=False,
                production_authorized=False, authorization='not-established')


def assess_fixed_pair(first, first_files, second, second_files):
    """Two independently checked DATA samples. No live lifetime or timing claim."""
    result = assess_fixed_maps(first, first_files)
    assess_fixed_maps(second, second_files)
    _require(first == second and first_files == second_files, 'Maps or file identity changed between samples')
    return dict(result, samples=2, continuous_identity_proven=False)
