"""Relative layout observations for one fixed sleep control, NOT an admission policy.

Pure DATA analysis. No command, PID, file access, or mapping path resolution.
The expected shapes are for 4 KiB pages and the reviewed 9512-byte ARM DSO.
"""
import hashlib
import re

PAGE = 4096
LIBPATH = '/usr/lib/arm-linux-gnueabihf/libarmmem-v6l.so'
LIBPIN = 'aab4f3f21955a90103056c5c9fe09685fe4d81320fa8a5b62d279c5135d7cc8d'
# Values in pages: start relative to first lib VMA, length, file offset, perms.
# PT_LOAD0 ends at 0x1a64; LOAD1 starts 0x11f18/off 0x1f18,
# ends 0x1202c in memory. RELRO [0x11f18,0x12000) protects its first page.
# The offset of the non-accessible hole is a loader hypothesis, not PT_LOAD data.
EXPECTED_ROWS = ((0, 2, 0, 'r-xp'), (2, 15, 2, '---p'),
                 (17, 1, 1, 'r--p'), (18, 1, 2, 'rw-p'))
LINE = re.compile(rb'([0-9a-f]{1,8})-([0-9a-f]{1,8}) ([r-][w-][x-][ps]) ([0-9a-f]{1,16}) ([0-9a-f]{1,8}):([0-9a-f]{1,8}) ([0-9]{1,20})(?: +([^\n]*))?')


def summarize(raw, inventory):
    """Project the two targets. No addresses, raw maps or unknown names returned.

    Non-target rows are accounted for by category only, not fully validated as
    admissible. False predicates are reportable observations, not exceptions
    to be turned into new allowances.
    """
    if type(raw) is not bytes or not 0 < len(raw) <= 65536 or not raw.endswith(b'\n'):
        raise ValueError('maps envelope')
    lines = raw[:-1].split(b'\n')
    if len(lines) > 256:
        raise ValueError('maps row count')
    lib = inventory['armmem_v6']
    if (lib['path'], lib['sha256'], lib['bytes']) != (LIBPATH, LIBPIN, 9512):
        raise ValueError('not fixed DSO')
    paths = {inventory[r]['path'].encode(): tuple(inventory[r]['id'])
             for r in ('control', 'libc', 'loader', 'armmem_v6')}
    identity = paths[LIBPATH.encode()]
    if len(paths) != 4 or len(set(paths.values())) != 4 or any(len(v)!=3 or v[2]<=0 for v in paths.values()):
        raise ValueError('file identities')
    rows, special = [], {b'[sigpage]': [], b'[vectors]': []}
    aliases = unknown = mismatches = 0
    last = base = 0
    for line in lines:
        m = LINE.fullmatch(line) if 0 < len(line) <= 1536 else None
        if not m:
            raise ValueError('maps row grammar')
        lo, hi, perm, off, major, minor, ino, name = m.groups()
        lo, hi, off = (int(x, 16) for x in (lo, hi, off))
        devino = (int(major, 16), int(minor, 16), int(ino))
        if not 0 < lo < hi or lo < last or any(x % PAGE for x in (lo, hi, off)):
            raise ValueError('maps page ranges')
        last = hi
        perm = perm.decode('ascii')
        if name in paths and devino != paths[name]:
            mismatches += 1
        if name == LIBPATH.encode() and devino == identity:
            if not rows:
                base = lo
            rows.append(((lo-base)//PAGE, (hi-lo)//PAGE, off//PAGE, perm))
        elif devino == identity:
            aliases += 1
        if name in special:
            special[name].append(hi-lo == PAGE and devino == (0,0,0) and off == 0
                                 and perm == 'r-xp' and (name != b'[vectors]' or lo == 0xffff0000))
        elif name not in paths:
            if (devino != (0,0,0) or off or 'x' in perm or name not in (None,b'',b'[stack]',b'[heap]')):
                unknown += 1
    return dict(rows_total=len(lines), maps_sha256=hashlib.sha256(raw).hexdigest(),
                library_relative_pages=rows, library_shape_matches=tuple(rows)==EXPECTED_ROWS,
                alias_rows=aliases, path_id_mismatches=mismatches, other_unexpected_rows=unknown,
                sigpage_count=len(special[b'[sigpage]']), sigpage_shape_matches=special[b'[sigpage]']==[True],
                vectors_count=len(special[b'[vectors]']), vectors_shape_matches=special[b'[vectors]']==[True])
