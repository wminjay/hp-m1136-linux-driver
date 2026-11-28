# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded, offline inspection of the recorded ARM ELF load-image profile.

BYTES IN, FACTS OUT: no files, subprocesses, loader, device access or launch API.
The five immutable pins identify DATA from the completed v2 Pi B experiment;
they do not authorize another invocation. Production data is never classified
as fake. A caller-provided digest cannot extend the reviewed set.

This is deliberately NOT a general ELF validator. ET_DYN, TLS, unknown program
headers/dynamic tags and other ABI profiles are unsupported. Program headers,
not section names, locate the dynamic table and strings. Relocations, symbol
versions, instruction semantics, constructors, actual loader/library resolution,
running images and the kernel are NOT authenticated by this inspection. Result
objects are constructible data, not unforgeable capabilities. Even a pinned fake would need a separately authorized, fixed-root Linux launcher with
runtime/dependency/descriptor binding; none is implemented here.
"""
from dataclasses import dataclass, field
import hashlib
import re
import struct
from types import MappingProxyType

MAX_IMAGE = 2 * 1024 * 1024
MAX_MEMORY = 64 * 1024 * 1024
PAGE = 4096  # inspected file profile, NOT a statement about a running kernel
INTERPRETER = '/lib/ld-linux-armhf.so.3'
PRODUCTION_SHA256 = '7edabd4e3fa3f63afa34981c3dd70a6e8a4cc7aad9bd7762f01d2965e57410ee'
REVIEWED_FAKE_DATA = MappingProxyType({
    'audit-tests': (39108, '1501251428c683282bf1b91b2e92d3d4ac316862330fbf180a197c8deab7e9f6'),
    'required-tests': (39120, '5f9fea424510db5c59bf9bb58edbbeff0175413ef78dae41a935050e97e619f6'),
    'journal-tests': (39084, '443f57a39f03c294593fdb5d4a3d98572af40257596b7142abae5d91a4b02153'),
    'fake-cli': (39572, '5e8014f5ef6c94b7fefa7260567fb42abe9eae9410d9c4797c42360fbf47c753'),
    'fault-cli': (40132, '67d328a59b9c2782e606433ed0a92c73885bf9f1e99973c7c3ceb19f4cc6fcbe'),
})
HEADER = struct.Struct('<16sHHIIIIIHHHHHH')
PROGRAM = struct.Struct('<8I')
DYNAMIC = struct.Struct('<iI')
LOAD, DYNTAB, INTERP, NOTE, PHDR = 1, 2, 3, 4, 6
EXIDX, STACK, RELRO = 0x70000001, 0x6474e551, 0x6474e552
# These are the only dynamic tags used by the recorded files. No RPATH/RUNPATH,
# AUDIT/DEPAUDIT, FILTER/AUXILIARY, TEXTREL, FLAGS or FLAGS_1 interpretation.
DYNAMIC_TAGS = frozenset((0, 1, 2, 3, 5, 6, 10, 11, 12, 13, 17, 18, 19,
                          20, 21, 23, 25, 26, 27, 28,
                          0x6ffffef5, 0x6ffffff0, 0x6ffffffe, 0x6fffffff))


class ImageFault(ValueError):
    """Unsupported, malformed, unreviewed or production image; never retry authority."""


def _need(condition, message):
    if not condition:
        raise ImageFault(message)


@dataclass(frozen=True, slots=True)
class Segment:
    kind: int
    offset: int
    address: int
    physical_address: int
    file_size: int
    memory_size: int
    flags: int
    alignment: int


@dataclass(frozen=True, slots=True)
class LoadFacts:
    sha256: str
    image_bytes: int
    entry: int
    interpreter: str
    needed: tuple[str, ...]
    load_segments: tuple[Segment, ...]
    dynamic_entries: tuple[tuple[int, int], ...]
    profile: str = field(default='elf32-arm-eabi5-hard-float-exec-data-v1', init=False)
    execution_authorized: bool = field(default=False, init=False)
    running_image_attested: bool = field(default=False, init=False)
    dependency_closure_verified: bool = field(default=False, init=False)
    instruction_set_verified: bool = field(default=False, init=False)
    symbols_and_relocations_verified: bool = field(default=False, init=False)
    executable_fd_bound: bool = field(default=False, init=False)


@dataclass(frozen=True, slots=True)
class FakeDataFacts:
    historical_role: str
    image: LoadFacts
    execution_authorized: bool = field(default=False, init=False)
    production_enabled: bool = field(default=False, init=False)


def inspect_arm_load_image(data: bytes) -> LoadFacts:
    """Inspect the narrow ELF32/ARM/EABI5/hard-float ET_EXEC file profile.

    Accepting loader metadata alone does NOT establish a safe/usable executable.
    In particular this function can inspect production bytes as DATA, without
    granting admission. Section headers are bounds-checked but not interpreted.
    """
    _need(type(data) is bytes and HEADER.size <= len(data) <= MAX_IMAGE,
          'Bounded immutable ELF bytes required')

    def window(offset, size):
        _need(0 <= offset <= len(data) and 0 <= size <= len(data) - offset,
              'ELF file range outside input')
        return data[offset:offset + size]

    (ident, kind, machine, version, entry, phoff, shoff, flags,
     ehsize, phsize, phnum, shsize, shnum, shnames) = HEADER.unpack_from(data)
    _need(ident == b'\x7fELF\x01\x01\x01' + bytes(9), 'Unsupported ELF identity')
    _need((kind, machine, version, flags) == (2, 40, 1, 0x05000400),
          'Unsupported ELF ARM executable ABI profile')
    _need(ehsize == 52 and phoff == 52 and phsize == 32 and 1 <= phnum <= 32,
          'Unsupported program header table')
    _need(shsize == 40 and 1 <= shnum <= 128 and 0 < shnames < shnum and
          shoff >= phoff + phnum * phsize and shoff % 4 == 0,
          'Unsupported section table bounds')
    window(shoff, shnum * shsize)
    raw_programs = window(phoff, phnum * phsize)
    programs = tuple(Segment(*values) for values in PROGRAM.iter_unpack(raw_programs))
    for p in programs:
        _need(p.kind in (LOAD, DYNTAB, INTERP, NOTE, PHDR, EXIDX, STACK, RELRO),
              'Unsupported program header kind')
        window(p.offset, p.file_size)
        _need(p.file_size <= p.memory_size and p.address + p.memory_size <= 2**32 and
              p.physical_address == p.address, 'Invalid segment memory range')
        _need(p.flags in (4, 5, 6), 'Unsupported or writable-executable segment flags')
        _need(p.alignment > 0 and p.alignment <= PAGE and
              p.alignment & (p.alignment - 1) == 0 and
              p.offset % p.alignment == p.address % p.alignment,
              'Unsupported segment alignment')

    loads = tuple(p for p in programs if p.kind == LOAD)
    _need(1 <= len(loads) <= 16, 'Missing/excess load segments')
    _need(all(p.alignment == PAGE and p.file_size > 0 for p in loads),
          'Unsupported load segment profile')
    _need(sum(p.memory_size for p in loads) <= MAX_MEMORY and
          max(p.address + p.memory_size for p in loads) - min(p.address for p in loads) <= MAX_MEMORY,
          'Excess declared memory span')
    for previous, current in zip(loads, loads[1:]):
        _need((previous.address + previous.memory_size + PAGE - 1) // PAGE <= current.address // PAGE,
              'Unordered/overlapping virtual load pages')
        _need(previous.offset + previous.file_size <= current.offset,
              'Unordered/overlapping file load bytes')

    def mapped(address, size, *, required_flags=4, forbidden_flags=0):
        _need(size > 0 and address + size <= 2**32, 'Invalid mapped range')
        matches = [p for p in loads if p.address <= address and
                   address + size <= p.address + p.file_size]
        _need(len(matches) == 1, 'Address not uniquely file-backed')
        p = matches[0]
        _need(p.flags & required_flags == required_flags and not p.flags & forbidden_flags,
              'Mapped range permission mismatch')
        return p.offset + address - p.address

    def one(tag):
        matches = [p for p in programs if p.kind == tag]
        _need(len(matches) == 1, 'Missing/duplicate required program header')
        return matches[0]

    _need(entry % 4 == 0, 'Unsupported entry alignment')
    mapped(entry, 4, required_flags=5, forbidden_flags=2)
    for p in programs:
        if p.kind not in (LOAD, STACK):
            _need(p.file_size == p.memory_size and p.file_size > 0 and
                  mapped(p.address, p.file_size) == p.offset,
                  'Program header not backed by matching load bytes')
    ph = one(PHDR)
    _need((ph.offset, ph.file_size, ph.flags) == (phoff, phnum * phsize, 4),
          'Inconsistent PHDR mapping')
    mapped(ph.address, ph.file_size, forbidden_flags=2)
    _need(any(p.offset == 0 and p.file_size >= phoff + phnum * phsize and p.flags == 5 for p in loads),
          'ELF headers not in read-execute mapping')
    stack = one(STACK)
    _need((stack.offset, stack.address, stack.file_size, stack.memory_size, stack.flags) == (0, 0, 0, 0, 6),
          'Unsupported stack declaration')
    relro = one(RELRO)
    _need(relro.flags == 4 and (relro.address + relro.file_size) % PAGE == 0,
          'Unsupported RELRO declaration')
    mapped(relro.address, relro.file_size, required_flags=6, forbidden_flags=1)
    interp = one(INTERP)
    _need(interp.flags == 4 and 1 <= interp.file_size <= 128, 'Unsupported interpreter segment')
    mapped(interp.address, interp.file_size, forbidden_flags=2)
    _need(window(interp.offset, interp.file_size) == INTERPRETER.encode('ascii') + b'\0',
          'Unsupported interpreter path')
    dynamic = one(DYNTAB)
    _need(dynamic.flags == 6 and dynamic.file_size % 8 == 0 and dynamic.file_size <= 4096,
          'Unsupported dynamic table bounds')
    mapped(dynamic.address, dynamic.file_size, required_flags=6, forbidden_flags=1)
    singleton = {}; needed_offsets = []; entries = []; ended = False
    for tag, value in DYNAMIC.iter_unpack(window(dynamic.offset, dynamic.file_size)):
        _need(tag in DYNAMIC_TAGS, 'Unsupported dynamic tag')
        if ended:
            _need(tag == value == 0, 'Nonzero dynamic entry after terminator')
            continue
        if tag == 0:
            _need(value == 0, 'Nonzero dynamic terminator')
            ended = True
            continue
        entries.append((tag, value))
        if tag == 1:
            needed_offsets.append(value)
        else:
            _need(tag not in singleton, 'Duplicate dynamic singleton')
            singleton[tag] = value
    _need(ended and 1 <= len(needed_offsets) <= 16, 'Missing dynamic end/dependencies')
    _need({5, 6, 10, 11} <= singleton.keys() and singleton[11] == 16,
          'Missing/unsupported dynamic string or symbol description')
    _need(singleton.get(21, 0) == 0, 'Nonzero on-disk loader debug pointer')
    string_size = singleton[10]
    _need(1 <= string_size <= 128 * 1024, 'Dynamic string size out of bounds')
    strings = window(mapped(singleton[5], string_size, forbidden_flags=2), string_size)
    _need(strings[0] == strings[-1] == 0, 'Unterminated dynamic string table')
    mapped(singleton[6], 16, forbidden_flags=2)  # NOT symbol/relocation certification
    needed = []
    for offset in needed_offsets:
        _need(0 < offset < len(strings), 'Dependency string offset out of bounds')
        end = strings.find(b'\0', offset, min(len(strings), offset + 129))
        _need(end > offset, 'Missing/bounded dependency name required')
        raw = strings[offset:end]
        _need(re.fullmatch(rb'[A-Za-z0-9][A-Za-z0-9_.+\-]{0,127}', raw) is not None,
              'Unsupported dependency name/path')
        name = raw.decode('ascii')
        _need(name not in needed, 'Duplicate dependency name')
        needed.append(name)
    # Inspect additional pointer/span metadata without interpreting relocations.
    for tag in (12, 13):
        if tag in singleton:
            mapped(singleton[tag], 4, required_flags=5, forbidden_flags=2)
    for pointer, length, unit in ((17, 18, 8), (23, 2, 8), (25, 27, 4), (26, 28, 4)):
        _need((pointer in singleton) == (length in singleton), 'Unpaired dynamic pointer/size')
        if pointer in singleton:
            size = singleton[length]
            _need(0 < size <= 128 * 1024 and size % unit == 0, 'Invalid dynamic span size')
            mapped(singleton[pointer], size)
    _need(singleton.get(19, 8) == 8 and singleton.get(20, 17) == 17,
          'Unsupported relocation entry profile')
    for tag, size in ((3, 4), (0x6ffffef5, 16), (0x6ffffff0, 2), (0x6ffffffe, 16)):
        if tag in singleton:
            mapped(singleton[tag], size)
    _need((0x6ffffffe in singleton) == (0x6fffffff in singleton) and
          1 <= singleton.get(0x6fffffff, 1) <= 16, 'Unsupported version-needs description')
    return LoadFacts(hashlib.sha256(data).hexdigest(), len(data), entry, INTERPRETER,
                     tuple(needed), loads, tuple(entries))


def inspect_pinned_fake(data: bytes) -> FakeDataFacts:
    """Classify only exact previously audited fake DATA; never grant execution."""
    _need(type(data) is bytes and 52 <= len(data) <= MAX_IMAGE, 'Bounded immutable ELF bytes required')
    checksum = hashlib.sha256(data).hexdigest()
    _need(checksum != PRODUCTION_SHA256, 'Production execution policy remains disabled')
    matches = [name for name, pin in REVIEWED_FAKE_DATA.items() if pin == (len(data), checksum)]
    _need(len(matches) == 1, 'Image is not previously reviewed fake data')
    facts = inspect_arm_load_image(data)
    _need(facts.needed == ('libc.so.6',), 'Unexpected pinned fake direct dependencies')
    return FakeDataFacts(matches[0], facts)
