# SPDX-License-Identifier: GPL-2.0-or-later
"""Data-only ELF profile tests. Never execute or load the retained ARM files."""
import ast
from dataclasses import FrozenInstanceError
import hashlib
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import unittest
from unittest.mock import patch

from driver_reimplementation import print_linux_image as image

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301')
ASSESSMENT_SHA = 'a3f4c39d2ea82cb01c13f005cad632b4cf9c7ec9a21e6a98df59d42a284e1163'
PRODUCTION = 'production-build-only/m1136-print-usb'


def put(data, offset, value, fmt='<I'):
    result = bytearray(data)
    struct.pack_into(fmt, result, offset, value)
    return bytes(result)


def programs(data):
    h = image.HEADER.unpack_from(data)
    return [(h[5] + i * 32, image.Segment(*image.PROGRAM.unpack_from(data, h[5] + i * 32)))
            for i in range(h[10])]


def program(data, kind, ordinal=0):
    return [item for item in programs(data) if item[1].kind == kind][ordinal]


def phput(data, kind, field, value, ordinal=0):
    return put(data, program(data, kind, ordinal)[0] + field * 4, value)


def dynamics(data):
    p = program(data, image.DYNTAB)[1]
    result = []
    for tag, value in image.DYNAMIC.iter_unpack(data[p.offset:p.offset + p.file_size]):
        if tag == 0:
            break
        result.append((tag, value))
    return result


def set_dynamic(data, entries):
    p = program(data, image.DYNTAB)[1]
    content = b''.join(image.DYNAMIC.pack(*entry) for entry in entries)
    if len(content) + 8 > p.file_size:
        raise ValueError('Test fixture dynamic capacity')
    content += bytes(p.file_size - len(content))
    return data[:p.offset] + content + data[p.offset + p.file_size:]


class LoadImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = (ROOT / BASE / 'assessment.json').read_bytes()
        if hashlib.sha256(raw).hexdigest() != ASSESSMENT_SHA:
            raise RuntimeError('Recorded Pi assessment changed')
        pins = json.loads(raw)['artifact_hashes']
        cls.samples = {}
        for name in (*image.REVIEWED_FAKE_DATA, PRODUCTION):
            relative = 'remote-evidence-reviewed/build-evidence/' + name
            data = (ROOT / BASE / relative).read_bytes()
            if hashlib.sha256(data).hexdigest() != pins[relative]:
                raise RuntimeError('Retained ELF fixture changed')
            cls.samples[name] = data
        cls.data = cls.samples['fake-cli']

    def refused(self, data):
        with self.assertRaises(image.ImageFault):
            image.inspect_arm_load_image(data)

    def test_six_actual_loader_profiles(self):
        for name, data in self.samples.items():
            with self.subTest(name=name):
                facts = image.inspect_arm_load_image(data)
                self.assertEqual(facts.image_bytes, len(data))
                self.assertEqual(facts.sha256, hashlib.sha256(data).hexdigest())
                self.assertEqual(facts.interpreter, image.INTERPRETER)
                expected = ('libusb-1.0.so.0', 'libc.so.6') if name == PRODUCTION else ('libc.so.6',)
                self.assertEqual(facts.needed, expected)
                self.assertEqual(len(facts.load_segments), 2)
                for field in ('execution_authorized', 'running_image_attested', 'dependency_closure_verified',
                              'instruction_set_verified', 'symbols_and_relocations_verified', 'executable_fd_bound'):
                    self.assertIs(getattr(facts, field), False)

    def test_five_exact_fake_data_pins(self):
        for name, pin in image.REVIEWED_FAKE_DATA.items():
            with self.subTest(name=name):
                data = self.samples[name]
                self.assertEqual(pin, (len(data), hashlib.sha256(data).hexdigest()))
                facts = image.inspect_pinned_fake(data)
                self.assertEqual(facts.historical_role, name)
                self.assertFalse(facts.execution_authorized)
                self.assertFalse(facts.production_enabled)

    def test_production_rejected_as_fake(self):
        with self.assertRaisesRegex(image.ImageFault, 'Production execution policy remains disabled'):
            image.inspect_pinned_fake(self.samples[PRODUCTION])

    def test_no_caller_digest_or_role_override(self):
        with self.assertRaises(TypeError):
            image.inspect_pinned_fake(self.samples[PRODUCTION], sha256=image.PRODUCTION_SHA256)
        with self.assertRaises(TypeError):
            image.inspect_pinned_fake(self.data, role='fake-cli')

    def test_pins_and_results_immutable_but_not_capabilities(self):
        with self.assertRaises(TypeError):
            image.REVIEWED_FAKE_DATA['extra'] = (52, '0' * 64)
        facts = image.inspect_pinned_fake(self.data)
        for obj, field in ((facts, 'execution_authorized'), (facts.image, 'execution_authorized'),
                           (facts.image.load_segments[0], 'flags')):
            with self.assertRaises(FrozenInstanceError):
                setattr(obj, field, True)
        with self.assertRaises(TypeError):
            image.FakeDataFacts('not-a-token', facts.image, execution_authorized=True)

    def test_mutable_inputs_and_size_bounds(self):
        for data in (None, '', [], {}, True, bytearray(self.data), memoryview(self.data), b'', bytes(51),
                     bytes(image.MAX_IMAGE + 1)):
            with self.subTest(kind=type(data).__name__):
                self.refused(data)
                with self.assertRaises(image.ImageFault):
                    image.inspect_pinned_fake(data)

    def test_every_real_cli_truncation(self):
        # All 39,572 proper prefixes; file section-table BOUNDS are part of the
        # narrow profile, although section contents are not interpreted.
        for length in range(len(self.data)):
            with self.assertRaises(image.ImageFault, msg=str(length)):
                image.inspect_arm_load_image(self.data[:length])

    def test_bad_identification(self):
        for offset in range(16):
            changed = bytearray(self.data); changed[offset] ^= 0xff
            self.refused(bytes(changed))

    def test_bad_abi_and_header_sizes(self):
        for offset, values, fmt in ((16, (0, 1, 3), '<H'), (18, (0, 3, 62), '<H'),
                                   (20, (0, 2), '<I'), (36, (0, 0x05000200, 0x05000600, 0x05000401), '<I'),
                                   (40, (0, 51, 53), '<H'), (42, (0, 31, 33), '<H'),
                                   (44, (0, 33, 65535), '<H'), (46, (0, 39, 41), '<H'),
                                   (48, (0, 129, 65535), '<H'), (50, (0, 29, 65535), '<H')):
            for value in values:
                with self.subTest(offset=offset, value=value):
                    self.refused(put(self.data, offset, value, fmt))

    def test_header_table_offsets(self):
        for value in (0, 48, 53, 0xffffffff):
            self.refused(put(self.data, 28, value))
        for value in (0, 52, 341, len(self.data) - 4, 0xffffffff):
            self.refused(put(self.data, 32, value))

    def test_entry_must_be_aligned_file_backed_executable(self):
        writable = program(self.data, image.LOAD, 1)[1]
        for entry in (0, 1, 0xffffffff, writable.address, writable.address + writable.file_size):
            self.refused(put(self.data, 24, entry))

    def test_unknown_program_kind_including_tls(self):
        for kind in (0, 5, 7, 0xffffffff):
            self.refused(phput(self.data, image.NOTE, 0, kind))

    def test_missing_or_duplicate_program_headers(self):
        for tag in (image.PHDR, image.INTERP, image.DYNTAB, image.STACK, image.RELRO):
            with self.subTest(tag=tag):
                self.refused(phput(self.data, tag, 0, image.NOTE))
                self.refused(phput(self.data, image.NOTE, 0, tag))

    def test_segment_bounds_and_memory_overflow(self):
        for field, value in ((1, 0xffffffff), (4, 0xffffffff), (5, 0xffffffff), (3, 0), (5, 1)):
            self.refused(phput(self.data, image.LOAD, field, value))
        self.refused(phput(self.data, image.LOAD, 4, 0))

    def test_alignment_and_writable_executable(self):
        for align in (0, 3, 0x2000, 0x80000000):
            self.refused(phput(self.data, image.LOAD, 7, align))
        for flags in (0, 1, 2, 3, 7, 0x10000005):
            self.refused(phput(self.data, image.LOAD, 6, flags))
        self.refused(phput(self.data, image.LOAD, 1, 1))

    def test_overlapping_or_reversed_load_segments(self):
        first_offset, first = program(self.data, image.LOAD)
        second_offset, second = program(self.data, image.LOAD, 1)
        d = bytearray(self.data)
        d[first_offset:first_offset + 32], d[second_offset:second_offset + 32] = (
            self.data[second_offset:second_offset + 32], self.data[first_offset:first_offset + 32])
        self.refused(bytes(d))
        # Keep alignment congruence and physical address consistent so this
        # targets virtual page overlap, not an unrelated invalid header flag.
        address = first.address + (second.address % image.PAGE)
        d = phput(self.data, image.LOAD, 2, address, 1)
        self.refused(phput(d, image.LOAD, 3, address, 1))

    def test_declared_memory_bounded(self):
        self.refused(phput(self.data, image.LOAD, 5, image.MAX_MEMORY + 1, 1))

    def test_program_file_and_virtual_mapping_must_agree(self):
        p = program(self.data, image.INTERP)[1]
        self.refused(phput(self.data, image.INTERP, 1, p.offset + 1))
        self.refused(phput(self.data, image.DYNTAB, 4, 8))  # memory span mismatch

    def test_phdr_stack_and_relro_declarations(self):
        self.refused(phput(self.data, image.PHDR, 6, 5))
        self.refused(phput(self.data, image.STACK, 6, 5))
        self.refused(phput(self.data, image.STACK, 1, 16))
        self.refused(phput(self.data, image.RELRO, 6, 6))
        p = program(self.data, image.RELRO)[1]
        d = phput(self.data, image.RELRO, 4, p.file_size - 1)
        self.refused(phput(d, image.RELRO, 5, p.memory_size - 1))

    def test_interpreter_exact_path_and_termination(self):
        p = program(self.data, image.INTERP)[1]
        for offset in (p.offset, p.offset + 6, p.offset + p.file_size - 1):
            d = bytearray(self.data); d[offset] ^= 1
            self.refused(bytes(d))
        self.refused(phput(self.data, image.INTERP, 6, 6))

    def test_dynamic_table_size_and_flags(self):
        for size in (0, 7, 4097):
            d = phput(self.data, image.DYNTAB, 4, size)
            self.refused(phput(d, image.DYNTAB, 5, size))
        self.refused(phput(self.data, image.DYNTAB, 6, 5))

    def test_dynamic_loader_hooks_and_unknown_flags_rejected(self):
        for tag in (15, 29, 22, 24, 30, 0x6ffffffb, 0x6ffffefb, 0x6ffffefc,
                    0x7fffffff, 0x7ffffffd, -1, 0x12345678):
            entries = dynamics(self.data); entries[1] = (tag, 0)
            with self.subTest(tag=tag):
                with self.assertRaisesRegex(image.ImageFault, 'Unsupported dynamic tag'):
                    image.inspect_arm_load_image(set_dynamic(self.data, entries))

    def test_dynamic_duplicate_singleton(self):
        entries = dynamics(self.data)
        entries[1] = next(item for item in entries if item[0] == 5)
        with self.assertRaisesRegex(image.ImageFault, 'Duplicate dynamic singleton'):
            image.inspect_arm_load_image(set_dynamic(self.data, entries))

    def test_dynamic_end_padding_and_missing_end(self):
        p = program(self.data, image.DYNTAB)[1]
        end = p.offset + len(dynamics(self.data)) * 8
        self.refused(put(self.data, end + 4, 1))
        self.refused(put(self.data, end + 8, 1))
        size = end - p.offset
        d = phput(self.data, image.DYNTAB, 4, size)
        with self.assertRaisesRegex(image.ImageFault, 'Missing dynamic end'):
            image.inspect_arm_load_image(phput(d, image.DYNTAB, 5, size))

    def test_missing_needed_and_required_tables(self):
        for tag in (1, 5, 6, 10, 11):
            self.refused(set_dynamic(self.data, [e for e in dynamics(self.data) if e[0] != tag]))

    def test_duplicate_needed(self):
        entries = dynamics(self.data); entries.append(entries[0])
        with self.assertRaisesRegex(image.ImageFault, 'Duplicate dependency'):
            image.inspect_arm_load_image(set_dynamic(self.data, entries))

    def test_dynamic_strings_not_resolved_from_bss_or_other_bytes(self):
        writable = program(self.data, image.LOAD, 1)[1]
        for address in (0, 0xffffffff, writable.address, writable.address + writable.file_size):
            entries = [(tag, address if tag == 5 else value) for tag, value in dynamics(self.data)]
            self.refused(set_dynamic(self.data, entries))

    def test_dynamic_string_size_offsets_and_nuls(self):
        entries = dynamics(self.data)
        for size in (0, 128 * 1024 + 1, 0xffffffff):
            self.refused(set_dynamic(self.data, [(t, size if t == 10 else v) for t, v in entries]))
        for offset in (0, dict(entries)[10], 0xffffffff):
            self.refused(set_dynamic(self.data, [(t, offset if t == 1 else v) for t, v in entries]))
        first = program(self.data, image.LOAD)[1]
        start = first.offset + dict(entries)[5] - first.address
        for offset in (start, start + dict(entries)[10] - 1):
            d = bytearray(self.data); d[offset] = 65; self.refused(bytes(d))

    def test_dependency_path_encoding_and_empty_name(self):
        location = self.data.index(b'libc.so.6\0')
        for replacement in (b'/tmp/evil', b'../lib.so', b'libc\x00so.6', b'libc.so.\xff', b'\0ibc.so.6'):
            d = self.data[:location] + replacement + self.data[location + 9:]
            if replacement == b'libc\x00so.6':
                # The loader consumes the first C string; a bounded SONAME
                # suffix isn't itself authorization. Classification still fails.
                self.assertEqual(image.inspect_arm_load_image(d).needed, ('libc',))
                with self.assertRaises(image.ImageFault): image.inspect_pinned_fake(d)
            else:
                self.refused(d)

    def test_no_dependency_resolution_claim(self):
        changed = self.data.replace(b'libc.so.6\0', b'libx.so.6\0')
        facts = image.inspect_arm_load_image(changed)
        self.assertEqual(facts.needed, ('libx.so.6',))
        self.assertFalse(facts.dependency_closure_verified)
        with self.assertRaises(image.ImageFault): image.inspect_pinned_fake(changed)

    def test_symbol_entry_size_and_debug_pointer(self):
        for tag, value in ((11, 24), (21, 1), (6, 0xffffffff)):
            self.refused(set_dynamic(self.data, [(t, value if t == tag else v) for t, v in dynamics(self.data)]))

    def test_dynamic_span_pairs_lengths_and_profiles(self):
        for tag in (17, 18, 23, 2, 25, 27, 26, 28):
            self.refused(set_dynamic(self.data, [e for e in dynamics(self.data) if e[0] != tag]))
        for tag, value in ((18, 7), (2, 0), (27, 3), (28, 128 * 1024 + 4),
                           (19, 16), (20, 7), (12, 0), (13, 0), (3, 0),
                           (0x6ffffef5, 0), (0x6ffffff0, 0), (0x6ffffffe, 0), (0x6fffffff, 17)):
            with self.subTest(tag=tag, value=value):
                self.refused(set_dynamic(self.data, [(t, value if t == tag else v) for t, v in dynamics(self.data)]))
        self.refused(set_dynamic(self.data, [e for e in dynamics(self.data) if e[0] != 0x6fffffff]))

    def test_section_metadata_not_loader_authority(self):
        # Change ALL section headers without touching program headers/dynamic
        # bytes. This is NOT declared a generally valid ELF or symbol audit.
        h = image.HEADER.unpack_from(self.data)
        changed = self.data[:h[6]] + bytes(h[12] * h[11]) + self.data[h[6] + h[12] * h[11]:]
        facts = image.inspect_arm_load_image(changed)
        self.assertEqual(facts.needed, ('libc.so.6',))
        self.assertFalse(facts.symbols_and_relocations_verified)
        with self.assertRaises(image.ImageFault): image.inspect_pinned_fake(changed)

    def test_one_byte_change_or_extra_bytes_never_classified_as_pin(self):
        for name, data in self.samples.items():
            for offset in (0, len(data) // 2, len(data) - 1):
                d = bytearray(data); d[offset] ^= 1
                with self.assertRaises(image.ImageFault): image.inspect_pinned_fake(bytes(d))
            with self.assertRaises(image.ImageFault): image.inspect_pinned_fake(data + b'\0')
        self.assertFalse(image.inspect_arm_load_image(self.data + b'\0').execution_authorized)

    def test_deterministic_noise_bounded_exception_contract(self):
        for index in range(256):
            raw = hashlib.shake_256(str(index).encode()).digest(52 + index)
            self.refused(raw)
        for index in range(256):
            d = bytearray(self.data)
            offset = int.from_bytes(hashlib.sha256(str(index).encode()).digest()[:4], 'little') % len(d)
            d[offset] ^= 1
            try:
                facts = image.inspect_arm_load_image(bytes(d))
            except image.ImageFault:
                pass
            else:
                self.assertFalse(facts.execution_authorized)
            with self.assertRaises(image.ImageFault): image.inspect_pinned_fake(bytes(d))

    def test_no_file_network_or_process_actions(self):
        def forbidden(*args, **kwargs):
            raise AssertionError('Side effect in data-only inspection')
        with patch('builtins.open', forbidden), patch.object(os, 'open', forbidden), \
             patch.object(os, 'execve', forbidden), patch.object(subprocess, 'Popen', forbidden), \
             patch.object(socket, 'socket', forbidden):
            for name, data in self.samples.items():
                self.assertFalse(image.inspect_arm_load_image(data).execution_authorized)
                if name != PRODUCTION:
                    self.assertFalse(image.inspect_pinned_fake(data).execution_authorized)

    def test_module_surface_and_python311_syntax(self):
        source = (ROOT / 'driver_reimplementation/print_linux_image.py').read_text()
        tree = ast.parse(source, feature_version=(3, 11))
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import): modules.update(n.name for n in node.names)
            if isinstance(node, ast.ImportFrom): modules.add(node.module)
        self.assertEqual(modules, {'dataclasses', 'hashlib', 're', 'struct', 'types'})
        self.assertFalse(any(isinstance(n, ast.Assert) for n in ast.walk(tree)))
        self.assertFalse(any(hasattr(image, name) for name in ('execute', 'launch', 'spawn', 'load_library', 'open')))


if __name__ == '__main__':
    unittest.main()
