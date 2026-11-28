# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure the file-backed executable pages of a retained Linux ARM child.

This is a read-only component for the fixed-page supervisor, not a launcher or
an admission decision. It never opens a path supplied by /proc/PID/maps. All
files must be supplied separately with reviewed byte digests. Actual private
code pages are read through the retained child's /proc directory, compared
with those bytes, then maps, lifetime and files are checked again.

The narrow ELF32/ARM profile rejects text relocations, executable BSS, writable
code, extra objects and anonymous executable mappings. Kernel-provided ARM
sigpage/vectors are classified separately; their contents are NOT measured.
Relocated/writable data, GOT targets, constructors' effects and future changes
are also outside this measurement. Matching samples do not authenticate an
approval, prove a maintenance window, or establish continuous runtime identity.

One cooperative owner thread, a dedicated single-threaded child blocked at its
rendezvous, trusted Linux/procfs and no external reaper/fd manipulation are
required. Signal handlers may set a stop flag, never raise/reenter this code.
The caller retains the child and must close its IPC and wait even on failure.
"""
from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
import os
from pathlib import PurePosixPath
import platform
import re
import stat
import struct
import subprocess

PAGE = 4096
MAX_FILE = 4 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
MAX_MAPS = 65536
CHUNK = 65536
EHDR = struct.Struct('<16sHHIIIIIHHHHHH')
PHDR = struct.Struct('<IIIIIIII')
ROW = re.compile(rb'([0-9a-f]{1,8})-([0-9a-f]{1,8}) ([r-][w-][x-][ps]) '
                 rb'([0-9a-f]{1,16}) ([0-9a-f]{1,8}):([0-9a-f]{1,8}) ([0-9]{1,20})(?: +([^\n]*))?')


class RuntimeTextFault(ValueError):
    pass


def need(condition, reason):
    if not condition:
        raise RuntimeTextFault(reason)


@dataclass(frozen=True)
class FileSpec:
    path: str
    size: int
    sha256: str
    uid: int
    mode: int  # exact permission bits, including special bits


@dataclass(frozen=True)
class Image:
    spec: FileSpec
    device: int
    inode: int
    data: bytes


@dataclass(frozen=True)
class Segment:
    offset: int
    address: int
    size: int
    memory: int
    flags: int

    @property
    def lo(self):
        return self.address // PAGE * PAGE

    @property
    def hi(self):
        return (self.address + self.memory + PAGE - 1) // PAGE * PAGE


@dataclass(frozen=True)
class Mapping:
    lo: int
    hi: int
    perms: bytes
    offset: int
    device: tuple
    inode: int
    path: str


def _path(path):
    need(type(path) is str and 0 < len(path) <= 1024 and path.startswith('/') and
         all(33 <= ord(c) <= 126 and c != '\\' for c in path) and
         str(PurePosixPath(path)) == path and '..' not in PurePosixPath(path).parts,
         'unambiguous pinned path required')


def elf_segments(data):
    """Return file type and LOAD segments, using program headers only."""
    need(type(data) is bytes and EHDR.size <= len(data) <= MAX_FILE, 'ELF byte bound')
    ident, kind, machine, version, _, phoff, _, flags, ehsize, phsize, count, _, _, _ = EHDR.unpack_from(data)
    need(ident[:7] == b'\x7fELF\x01\x01\x01' and ident[7] in (0, 3) and
         kind in (2, 3) and machine == 40 and version == 1 and ehsize == EHDR.size and
         flags & 0xff000000 == 0x05000000 and flags & 0x400 and not flags & 0x200,
         'expected ELF32 ARM EABI5 hard-float image')
    need(phsize == PHDR.size and 1 <= count <= 32 and phoff >= EHDR.size and
         phoff + count * phsize <= len(data), 'ELF program header bounds')
    loads = []
    dynamics = []
    for i in range(count):
        tag, offset, address, _, size, memory, perms, align = PHDR.unpack_from(data, phoff + i * phsize)
        if tag not in (1, 2):
            continue
        need(offset + size <= len(data) and address + memory <= 2**32 and size <= memory,
             'ELF segment bounds')
        if tag == 2:
            need(0 < size <= 65536 and size % 8 == 0, 'dynamic table bounds')
            dynamics.append((offset, size))
            continue
        need(memory > 0 and perms in (4, 5, 6) and (address - offset) % PAGE == 0 and
             (align in (0, 1) or (align & (align - 1) == 0 and (address - offset) % align == 0)),
             'unsupported LOAD permissions/alignment')
        if perms & 1:
            need(0 < size == memory, 'executable zero-fill unsupported')
        seg = Segment(offset, address, size, memory, perms)
        need(not loads or loads[-1].hi <= seg.lo, 'overlapping or unordered LOAD pages')
        loads.append(seg)
    need(loads and any(s.flags == 5 for s in loads) and len(dynamics) <= 1, 'missing text or duplicate dynamic table')
    for offset, size in dynamics:
        need(any(s.offset <= offset and offset + size <= s.offset + s.size for s in loads),
             'dynamic table outside LOAD')
        terminated = False
        for p in range(offset, offset + size, 8):
            tag, value = struct.unpack_from('<iI', data, p)
            if tag == 0:
                terminated = True
                break
            need(tag != 22 and not (tag == 30 and value & 4), 'text relocations unsupported')
        need(terminated, 'unterminated dynamic table')
    return kind, tuple(loads)


def parse_maps(data):
    need(type(data) is bytes and 0 < len(data) <= MAX_MAPS and data.endswith(b'\n'), 'maps byte/EOF bound')
    lines = data[:-1].split(b'\n')
    need(0 < len(lines) <= 256, 'maps row bound')
    rows = []
    previous = 0
    for line in lines:
        match = ROW.fullmatch(line) if 0 < len(line) <= 1536 else None
        need(match is not None, 'maps row grammar')
        a, b, perms, offset, major, minor, inode, path = match.groups()
        lo, hi, offset = int(a, 16), int(b, 16), int(offset, 16)
        need(0 < lo < hi <= 2**32 and lo >= previous and lo % PAGE == hi % PAGE == offset % PAGE == 0,
             'maps order/alignment')
        previous = hi
        need(path is None or all(32 <= c <= 126 for c in path), 'maps path encoding')
        rows.append(Mapping(lo, hi, perms, offset, (int(major, 16), int(minor, 16)),
                            int(inode), '' if path is None else path.decode('ascii')))
    return tuple(rows)


def measure_text(maps, images, read_memory):
    """Pure comparison using a bounded memory reader; returns no memory bytes.

    This API deliberately returns observations rather than a GO/allow flag.
    Filespecs and the reader are supplied by the live collector below, not
    derived from filenames or identities claimed by the target process.
    """
    need(type(images) is tuple and 1 <= len(images) <= 8, 'image inventory bound')
    by_path = {}
    identities = set()
    total = 0
    for image in images:
        need(type(image) is Image and type(image.spec) is FileSpec, 'pinned image required')
        f = image.spec
        _path(f.path)
        need(type(f.size) is int and 0 < f.size <= MAX_FILE and type(image.data) is bytes and
             len(image.data) == f.size and type(f.sha256) is str and re.fullmatch('[0-9a-f]{64}', f.sha256) and
             hashlib.sha256(image.data).hexdigest() == f.sha256, 'pinned image bytes differ')
        need(type(image.device) is int and image.device > 0 and type(image.inode) is int and image.inode > 0,
             'image identity required')
        identity = (os.major(image.device), os.minor(image.device), image.inode)
        need(f.path not in by_path and identity not in identities, 'distinct image roles required')
        identities.add(identity)
        total += f.size
        need(total <= MAX_TOTAL, 'total image byte bound')
        by_path[f.path] = (image, *elf_segments(image.data))
    rows = parse_maps(maps)
    grouped = {name: [] for name in by_path}
    specials = set()
    for row in rows:
        if row.path in by_path:
            image = by_path[row.path][0]
            need((row.device, row.inode) == ((os.major(image.device), os.minor(image.device)), image.inode),
                 'mapped file identity differs')
            need(row.perms in (b'r--p', b'r-xp', b'rw-p', b'---p'), 'file permissions unsupported')
            grouped[row.path].append(row)
            continue
        need((row.device, row.inode, row.offset) == ((0, 0), 0, 0), 'unreviewed file mapping')
        if not row.path:
            need(row.perms in (b'rw-p', b'r--p', b'---p'), 'anonymous executable/shared mapping')
            continue
        need(row.path not in specials, 'duplicate special mapping')
        specials.add(row.path)
        if row.path in ('[heap]', '[stack]'):
            need(row.perms == b'rw-p', 'heap/stack permissions')
        elif row.path == '[sigpage]':
            need(row.perms == b'r-xp' and row.hi - row.lo == PAGE, 'ARM sigpage profile')
        elif row.path == '[vectors]':
            need((row.lo, row.hi, row.perms) == (0xffff0000, 0xffff1000, b'r-xp'), 'ARM vectors profile')
        else:
            raise RuntimeTextFault('unreviewed named mapping')
    results = []
    measured = 0
    for name, (image, kind, loads) in by_path.items():
        mapped = grouped[name]
        need(mapped and any(r.offset == 0 for r in mapped), 'missing mapped object/header')
        text = [r for r in mapped if r.perms == b'r-xp']
        need(text, 'missing executable mapping')
        bases = set()
        for row in text:
            choices = {row.lo - s.lo - (row.offset - s.offset // PAGE * PAGE)
                       for s in loads if s.flags == 5 and
                       s.offset // PAGE * PAGE <= row.offset < s.offset // PAGE * PAGE + s.hi - s.lo}
            need(len(choices) == 1, 'ambiguous executable LOAD relation')
            bases.update(choices)
        need(len(bases) == 1, 'inconsistent object load bias')
        base = bases.pop()
        need(base >= 0 and base % PAGE == 0 and (kind != 2 or base == 0) and
             base + loads[-1].hi <= 2**32, 'invalid object load bias')
        for row in mapped:
            lo, hi = row.lo - base, row.hi - base
            need(loads[0].lo <= lo < hi <= loads[-1].hi, 'mapping outside LOAD span')
            position = lo
            while position < hi:
                seg = next((s for s in loads if s.lo <= position < s.hi), None)
                if seg is None:
                    following = min((s.lo for s in loads if s.lo > position), default=hi)
                    need(row.perms == b'---p', 'accessible inter-LOAD gap')
                    position = min(hi, following)
                    continue
                expected_perms = (b'r-xp',) if seg.flags == 5 else ((b'rw-p', b'r--p') if seg.flags == 6 else (b'r--p',))
                need(row.perms in expected_perms and
                     row.offset + position - lo == seg.offset // PAGE * PAGE + position - seg.lo,
                     'mapped LOAD permissions/offset differ')
                position = min(hi, seg.hi)
        for seg in (s for s in loads if s.flags == 5):
            spans = [(max(r.lo - base, seg.lo), min(r.hi - base, seg.hi)) for r in text
                     if r.lo - base < seg.hi and r.hi - base > seg.lo]
            cursor = seg.lo
            for lo, hi in spans:
                need(lo == cursor, 'missing executable LOAD page')
                cursor = hi
            need(cursor == seg.hi, 'missing executable LOAD tail')
        digest = hashlib.sha256()
        count = 0
        for row in text:
            for delta in range(0, row.hi - row.lo, CHUNK):
                amount = min(CHUNK, row.hi - row.lo - delta)
                measured += amount
                need(measured <= MAX_TOTAL, 'total memory byte bound')
                actual = read_memory(row.lo + delta, amount)
                expected = image.data[row.offset + delta:row.offset + delta + amount].ljust(amount, b'\0')
                need(type(actual) is bytes and len(actual) == amount, 'short/invalid process memory read')
                need(actual == expected, 'mapped executable bytes differ')
                digest.update(actual)
                count += amount
        results.append(dict(path=name, file_sha256=image.spec.sha256, executable_bytes=count,
                            executable_sha256=digest.hexdigest()))
    return dict(profile='linux-arm32-executable-pages-v1', files=results, measured_bytes=measured,
                maps_sha256=hashlib.sha256(maps).hexdigest(), mapping_count=len(rows),
                kernel_special_mappings=sorted(specials & {'[sigpage]', '[vectors]'}),
                kernel_special_text_verified=False, relocated_data_verified=False,
                continuous_identity_proven=False, production_authorized=False)


def _identity(s):
    return (s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid, s.st_size,
            s.st_nlink, s.st_mtime_ns, s.st_ctime_ns)


def _lifetime(data, pid):
    need(type(data) is bytes and 0 < len(data) <= 4096 and data.endswith(b'\n') and data.count(b'\n') == 1,
         'child stat bounds')
    prefix = str(pid).encode() + b' ('
    end = data.rfind(b') ')
    need(data.startswith(prefix) and end >= len(prefix), 'child stat identity')
    comm = data[len(prefix):end]
    fields = data[end + 2:-1].split(b' ')
    need(0 < len(comm) <= 64 and all(32 <= c <= 126 for c in comm) and len(fields) == 50 and
         fields[0] in (b'R', b'S') and all(re.fullmatch(rb'-?[0-9]{1,20}', v) for v in fields[1:]),
         'child stat layout/state')
    need(int(fields[1]) == os.getpid() and int(fields[17]) == 1 and 0 < int(fields[19]) < 2**64,
         'own living single-threaded child required')
    return dict(pid=pid, ppid=os.getpid(), start_ticks=int(fields[19]), threads=1)


def _read_proc_bytes(fd, maximum):
    # seq_file can return a short block before EOF. A complete newline or a
    # short first read must never hide subsequent mappings from the inventory.
    pieces = []
    count = 0
    for _ in range(128):
        block = os.read(fd, min(4096, maximum + 1 - count))
        if not block:
            return b''.join(pieces)
        count += len(block)
        need(count <= maximum, 'proc file byte bound')
        pieces.append(block)
    raise RuntimeTextFault('proc read-call bound')


def observe_child_text(child, specs, *, executable):
    """Read the retained Popen child's code, without signals, ptrace or wait.

    The parent must already have received its rendezvous and hold the child
    there. No process found by enumeration or PID alone is accepted. Denial of
    mem access is a failure, never a reason to elevate privileges or skip bytes.
    No observation is persisted here. All descriptors receive one close attempt.
    """
    need(platform.system() == 'Linux' and platform.machine() == 'armv6l' and struct.calcsize('P') == 4 and
         os.sysconf('SC_PAGE_SIZE') == PAGE, 'Linux ARMv6/32-bit page profile required')
    need(isinstance(child, subprocess.Popen) and child.returncode is None and
         type(child.pid) is int and 0 < child.pid < 2**31, 'retained unreaped child required')
    need(type(specs) is tuple and 1 <= len(specs) <= 8 and
         all(type(f) is FileSpec for f in specs) and executable in [f.path for f in specs], 'known image inventory required')
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    with ExitStack() as stack:
        def acquire(path, *, parent=None, directory=False):
            fd = os.open(path, flags | (os.O_DIRECTORY if directory else 0), dir_fd=parent)
            stack.callback(os.close, fd)
            return fd

        held = []
        total = 0
        for spec in specs:
            _path(spec.path)
            need(os.path.realpath(spec.path) == spec.path, 'canonical pinned file required')
            need(type(spec.size) is int and 0 < spec.size <= MAX_FILE and type(spec.uid) is int and spec.uid >= 0 and
                 type(spec.mode) is int and spec.mode in (0o400, 0o500, 0o644, 0o755), 'file spec bounds')
            total += spec.size
            need(total <= MAX_TOTAL, 'total image byte bound')
            fd = acquire(spec.path)
            before = os.fstat(fd)
            need(stat.S_ISREG(before.st_mode) and before.st_uid == spec.uid and
                 stat.S_IMODE(before.st_mode) == spec.mode and before.st_size == spec.size and before.st_nlink > 0,
                 'pinned file metadata differs')
            pieces = [os.pread(fd, min(CHUNK, spec.size - n), n) for n in range(0, spec.size, CHUNK)]
            data = b''.join(pieces)
            need(len(data) == spec.size and os.pread(fd, 1, spec.size) == b'', 'pinned file read bound')
            held.append((fd, _identity(before), Image(spec, before.st_dev, before.st_ino, data)))
        proc = acquire('/proc', directory=True)
        process = acquire(str(child.pid), parent=proc, directory=True)
        proc_id = _identity(os.fstat(proc))[:5]
        process_id = _identity(os.fstat(process))[:5]
        need(stat.S_ISDIR(proc_id[2]) and proc_id[3] == 0 and stat.S_ISDIR(process_id[2]) and
             process_id[3] == os.geteuid(), 'proc directory identity')

        def read_proc(leaf, maximum):
            fd = acquire(leaf, parent=process)
            return _read_proc_bytes(fd, maximum)

        def stable():
            need(child.returncode is None and _identity(os.fstat(proc))[:5] == proc_id and
                 _identity(os.stat('/proc', follow_symlinks=False))[:5] == proc_id and
                 _identity(os.fstat(process))[:5] == process_id and
                 _identity(os.stat(str(child.pid), dir_fd=proc, follow_symlinks=False))[:5] == process_id,
                 'child/proc namespace changed')
            for fd, identity, image in held:
                need(_identity(os.fstat(fd)) == identity and
                     _identity(os.stat(image.spec.path, follow_symlinks=False)) == identity and
                     os.path.realpath(image.spec.path) == image.spec.path, 'pinned file changed')
                if image.spec.path == executable:
                    need(_identity(os.stat('exe', dir_fd=process)) == identity, 'child executable differs')

        stable()
        first = _lifetime(read_proc('stat', 4096), child.pid)
        maps = read_proc('maps', MAX_MAPS)
        mem = acquire('mem', parent=process)
        mem_stat = os.fstat(mem)
        need(stat.S_ISREG(mem_stat.st_mode) and mem_stat.st_uid == os.geteuid(), 'child memory descriptor profile')
        result = measure_text(maps, tuple(image for _, _, image in held), lambda address, size: os.pread(mem, size, address))
        need(read_proc('maps', MAX_MAPS) == maps, 'maps changed during measurement')
        need(_lifetime(read_proc('stat', 4096), child.pid) == first, 'child lifetime changed')
        stable()
        return dict(result, **first, executable_metadata_matches=True)
