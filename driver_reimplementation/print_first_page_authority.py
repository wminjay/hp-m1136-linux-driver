# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed-page grant and supervisor wire formats. No issuance or permission.

Only a separately reviewed administrative action may create the root-owned
fixed approval. Encoding these bytes, presenting a digest or sending a packet
does not authorize anything. The C child independently requires that file,
its fixed registry stamp, current boot/parent/build/session, a short validity
interval, and the exact durable admission intent. Runtime and coordinated
maintenance checks remain the trusted approved parent's responsibility.
"""
from dataclasses import dataclass
import hashlib
import struct

GRANT_MAGIC = b'M1136APPROVAL1\0\0'
GATE_MAGIC = b'M1136FIRSTGATE1\0'
GRANT = struct.Struct('>16s32s32s32s32s32sIIQQQQQ32x')
PACKET = struct.Struct('>16sB7xIIQQ32s32s32s32s16x')
MAX_WINDOW_NS = 120_000_000_000


class AuthorityFault(ValueError):
    pass


def need(value, why):
    if not value:
        raise AuthorityFault(why)


def _pin(value):
    need(type(value) is bytes and len(value) == 32 and any(value), 'nonzero fixed digest/session required')
    return value


def _integer(value, lo, hi):
    need(type(value) is int and lo <= value <= hi, 'integer bounds')
    return value


@dataclass(frozen=True)
class Grant:
    plan: bytes
    build: bytes
    session: bytes
    scope: bytes
    boot: bytes
    parent_pid: int
    uid: int
    parent_start: int
    not_before_ns: int
    not_after_ns: int
    registry_dev: int
    registry_ino: int

    def encode(self):
        pins = tuple(_pin(v) for v in (self.plan, self.build, self.session, self.scope, self.boot))
        _integer(self.parent_pid, 1, 2**31-1)
        _integer(self.uid, 1, 2**32-1)
        for n in (self.parent_start, self.not_before_ns, self.not_after_ns, self.registry_ino):
            _integer(n, 1, 2**64-1)
        _integer(self.registry_dev, 0, 2**64-1)
        need(0 < self.not_after_ns - self.not_before_ns <= MAX_WINDOW_NS, 'short nonempty grant interval required')
        return GRANT.pack(GRANT_MAGIC, *pins, self.parent_pid, self.uid, self.parent_start,
                          self.not_before_ns, self.not_after_ns, self.registry_dev, self.registry_ino)


def parse_grant(raw):
    need(type(raw) is bytes and len(raw) == GRANT.size, 'grant size')
    magic, *fields = GRANT.unpack(raw)
    grant = Grant(*fields)
    need(magic == GRANT_MAGIC and grant.encode() == raw, 'grant magic/padding')
    return grant


def ready_packet(*, child_pid, parent_pid, registry_dev, registry_ino, capsule, session):
    _integer(child_pid, 1, 2**31-1); _integer(parent_pid, 1, 2**31-1)
    _integer(registry_dev, 0, 2**64-1); _integer(registry_ino, 1, 2**64-1)
    need(type(capsule) is bytes and len(capsule) == 280, 'capsule size')
    return PACKET.pack(GATE_MAGIC, 1, child_pid, parent_pid, registry_dev, registry_ino,
                       hashlib.sha256(capsule).digest(), _pin(session), bytes(32), bytes(32))


def admission_request(ready, *, grant_sha256, scope_sha256):
    """Wire bytes only, never an approval, runtime check or fsync receipt."""
    need(type(ready) is bytes and len(ready) == PACKET.size, 'ready packet size')
    fields = list(PACKET.unpack(ready))
    need(fields[0] == GATE_MAGIC and fields[1] == 1 and fields[-2:] == [bytes(32), bytes(32)] and
         PACKET.pack(*fields) == ready, 'canonical ready packet required')
    fields[1] = 2
    fields[-2:] = [_pin(grant_sha256), _pin(scope_sha256)]
    return PACKET.pack(*fields)
