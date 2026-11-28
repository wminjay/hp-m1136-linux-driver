"""Executable-memory mismatches must fail even with unchanged maps and pins."""
from dataclasses import replace
import hashlib
import os
import struct
import unittest
from unittest import mock

from driver_reimplementation import print_runtime_text as rt


def fixture(*, path='/opt/reviewed/backend', base=0x10000, inode=123, kind=3, flags=0x05000400):
    data = bytearray((n * 17 + 3) % 256 for n in range(0x3000))
    data[:52] = rt.EHDR.pack(b'\x7fELF\x01\x01\x01' + bytes(9), kind, 40, 1, 0x100,
                             52, 0, flags, 52, 32, 3, 0, 0, 0)
    rt.PHDR.pack_into(data, 52, 1, 0, 0, 0, 0x1800, 0x1800, 5, 0x10000)
    rt.PHDR.pack_into(data, 84, 1, 0x2000, 0x12000, 0, 0x1000, 0x2000, 6, 0x10000)
    rt.PHDR.pack_into(data, 116, 2, 0x2000, 0x12000, 0, 16, 16, 6, 4)
    struct.pack_into('<iIiI', data, 0x2000, 0, 0, 0, 0)
    data = bytes(data)
    spec = rt.FileSpec(path, len(data), hashlib.sha256(data).hexdigest(), 1000, 0o500)
    image = rt.Image(spec, os.makedev(179, 2), inode, data)
    rows = [f'{base:08x}-{base+0x2000:08x} r-xp 00000000 b3:02 {inode} {path}',
            f'{base+0x2000:08x}-{base+0x12000:08x} ---p 00002000 b3:02 {inode} {path}',
            f'{base+0x12000:08x}-{base+0x13000:08x} r--p 00002000 b3:02 {inode} {path}',
            f'{base+0x13000:08x}-{base+0x14000:08x} rw-p 00000000 00:00 0']
    return image, ('\n'.join(rows) + '\n').encode(), {base: data[:0x2000]}


def reader(memory):
    def read(address, size):
        for base, data in memory.items():
            if base <= address and address + size <= base + len(data):
                return data[address-base:address-base+size]
        raise AssertionError('unexpected memory access')
    return read


class RuntimeText(unittest.TestCase):
    def setUp(self):
        self.image, self.maps, self.memory = fixture()

    def measure(self, maps=None, images=None, memory=None):
        return rt.measure_text(self.maps if maps is None else maps,
                               (self.image,) if images is None else images,
                               reader(self.memory if memory is None else memory))

    def test_executable_pages_and_padding_are_measured(self):
        result = self.measure()
        self.assertEqual(result['measured_bytes'], 8192)
        self.assertEqual(result['files'][0]['executable_sha256'], hashlib.sha256(self.image.data[:8192]).hexdigest())
        self.assertIs(result['production_authorized'], False)
        self.assertIs(result['relocated_data_verified'], False)
        self.assertIs(result['continuous_identity_proven'], False)

    def test_private_code_change_with_identical_maps_and_file_is_rejected(self):
        data = bytearray(self.memory[0x10000]); data[0x600] ^= 1
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'executable bytes differ'):
            self.measure(memory={0x10000: bytes(data)})

    def test_changed_executable_padding_is_also_rejected(self):
        data = bytearray(self.memory[0x10000]); data[0x1900] ^= 1
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'executable bytes differ'):
            self.measure(memory={0x10000: bytes(data)})

    def test_short_memory_read_is_not_retried_or_padded(self):
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'short/invalid'):
            rt.measure_text(self.maps, (self.image,), lambda a, n: self.memory[a][:n-1])

    def test_aslr_and_two_objects(self):
        other, maps, memory = fixture(path='/usr/lib/fixture.so', base=0x600000, inode=456)
        result = self.measure(maps=self.maps+maps, images=(self.image, other), memory=self.memory | memory)
        self.assertEqual((result['measured_bytes'], len(result['files'])), (16384, 2))

    def test_missing_expected_dependency_is_rejected(self):
        other, _, _ = fixture(path='/usr/lib/fixture.so', base=0x600000, inode=456)
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'missing mapped object'):
            self.measure(images=(self.image, other))

    def test_unknown_file_mapping(self):
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'unreviewed file'):
            self.measure(maps=self.maps+b'00600000-00601000 r-xp 00000000 b3:02 999 /tmp/extra.so\n')

    def test_anonymous_executable_mapping(self):
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'anonymous executable'):
            self.measure(maps=self.maps+b'00600000-00601000 r-xp 00000000 00:00 0\n')

    def test_writable_executable_mapping(self):
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'permissions unsupported'):
            self.measure(maps=self.maps.replace(b'r-xp', b'rwxp'))

    def test_unexpected_executable_in_data_segment(self):
        with self.assertRaises(rt.RuntimeTextFault):
            self.measure(maps=self.maps.replace(b'r--p', b'r-xp'))

    def test_accessible_load_gap(self):
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'inter-LOAD gap'):
            self.measure(maps=self.maps.replace(b'---p', b'r--p'))

    def test_wrong_identity(self):
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'file identity differs'):
            self.measure(maps=self.maps.replace(b'b3:02 123', b'b3:02 124'))

    def test_wrong_offset(self):
        with self.assertRaises(rt.RuntimeTextFault):
            self.measure(maps=self.maps.replace(b'r--p 00002000', b'r--p 00001000'))

    def test_missing_executable_tail(self):
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'LOAD tail'):
            self.measure(maps=self.maps.replace(b'00010000-00012000', b'00010000-00011000'))

    def test_split_executable_mapping_is_fully_compared(self):
        split = (b'00010000-00011000 r-xp 00000000 b3:02 123 /opt/reviewed/backend\n'
                 b'00011000-00012000 r-xp 00001000 b3:02 123 /opt/reviewed/backend\n')
        self.assertEqual(self.measure(maps=split+self.maps.split(b'\n', 1)[1])['measured_bytes'], 8192)

    def test_invalid_maps_grammar_order_and_eof(self):
        for maps in (self.maps[:-1], self.maps+self.maps, self.maps.replace(b'r-xp', b'r-xs'), b'',
                     self.maps.replace(b'00010000', b'00010001', 1)):
            with self.subTest(maps=maps[:40]), self.assertRaises(rt.RuntimeTextFault):
                self.measure(maps=maps)

    def test_kernel_pages_are_explicitly_outside_measurement(self):
        maps = (self.maps+b'7f000000-7f001000 r-xp 00000000 00:00 0 [sigpage]\n'
                b'ffff0000-ffff1000 r-xp 00000000 00:00 0 [vectors]\n')
        result = self.measure(maps=maps)
        self.assertEqual(result['kernel_special_mappings'], ['[sigpage]', '[vectors]'])
        self.assertIs(result['kernel_special_text_verified'], False)
        self.assertEqual(result['measured_bytes'], 8192)

    def test_invalid_kernel_exception(self):
        for row in (b'7f000000-7f002000 r-xp 00000000 00:00 0 [sigpage]\n',
                    b'ffff0000-ffff1000 rwxp 00000000 00:00 0 [vectors]\n',
                    b'7f000000-7f001000 r-xp 00000000 00:00 0 [made-up]\n'):
            with self.subTest(row=row), self.assertRaises(rt.RuntimeTextFault):
                self.measure(maps=self.maps+row)

    def test_pinned_contents_cannot_be_replaced(self):
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'pinned image bytes'):
            self.measure(images=(replace(self.image, data=bytes(self.image.spec.size)),))

    def test_duplicate_image_roles(self):
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'distinct image'):
            self.measure(images=(self.image, self.image))

    def test_invalid_elf_header_and_segment_bounds(self):
        for offset, value in ((4, 2), (18, 62), (42, 31), (44, 0), (68, 0xff), (76, 7)):
            data = bytearray(self.image.data); data[offset] = value
            with self.subTest(offset=offset), self.assertRaises(rt.RuntimeTextFault):
                rt.elf_segments(bytes(data))

    def test_executable_bss_is_rejected(self):
        data = bytearray(self.image.data); struct.pack_into('<I', data, 52+20, 0x2000)
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'zero-fill'):
            rt.elf_segments(bytes(data))

    def test_overlapping_load_pages(self):
        data = bytearray(self.image.data); struct.pack_into('<I', data, 84+8, 0x2000)
        struct.pack_into('<I', data, 84+28, 4096)
        struct.pack_into('<I', data, 52+20, 0x3000)
        struct.pack_into('<I', data, 52+16, 0x3000)
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'overlapping'):
            rt.elf_segments(bytes(data))

    def test_both_textrel_encodings_are_rejected(self):
        for tag, value in ((22, 0), (30, 4)):
            data = bytearray(self.image.data); struct.pack_into('<iI', data, 0x2000, tag, value)
            with self.subTest(tag=tag), self.assertRaisesRegex(rt.RuntimeTextFault, 'text relocations'):
                rt.elf_segments(bytes(data))

    def test_unterminated_dynamic_table(self):
        data = bytearray(self.image.data); struct.pack_into('<iIiI', data, 0x2000, 1, 0, 1, 0)
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'unterminated'):
            rt.elf_segments(bytes(data))

    def test_non_pie_cannot_have_load_bias(self):
        image, maps, memory = fixture(kind=2)
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'load bias'):
            self.measure(maps=maps, images=(image,), memory=memory)

    def test_short_proc_block_is_not_mistaken_for_eof(self):
        extra = b'00600000-00601000 r-xp 00000000 b3:02 999 /tmp/extra.so\n'
        with mock.patch.object(rt.os, 'read', side_effect=[self.maps, extra, b'']) as read:
            result = rt._read_proc_bytes(8, rt.MAX_MAPS)
        self.assertEqual(read.call_count, 3)
        with self.assertRaisesRegex(rt.RuntimeTextFault, 'unreviewed file'):
            self.measure(maps=result)

    def test_proc_byte_limit_requires_actual_eof(self):
        with mock.patch.object(rt.os, 'read', side_effect=[b'ab', b'']):
            self.assertEqual(rt._read_proc_bytes(8, 2), b'ab')
        with mock.patch.object(rt.os, 'read', side_effect=[b'ab', b'c']):
            with self.assertRaisesRegex(rt.RuntimeTextFault, 'byte bound'):
                rt._read_proc_bytes(8, 2)

    def test_proc_read_error_and_call_limit_fail_closed(self):
        with mock.patch.object(rt.os, 'read', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                rt._read_proc_bytes(8, rt.MAX_MAPS)
        with mock.patch.object(rt.os, 'read', return_value=b'x'):
            with self.assertRaisesRegex(rt.RuntimeTextFault, 'read-call bound'):
                rt._read_proc_bytes(8, rt.MAX_MAPS)

    def test_lifetime_requires_own_running_single_thread(self):
        fields = [b'0'] * 50
        fields[0], fields[1], fields[17], fields[19] = b'S', str(os.getpid()).encode(), b'1', b'123'
        pack = lambda: b'1234 (fixture (own)) ' + b' '.join(fields) + b'\n'
        self.assertEqual(rt._lifetime(pack(), 1234)['start_ticks'], 123)
        for index, value in ((0, b'Z'), (1, b'0'), (17, b'2'), (19, b'0')):
            original = fields[index]
            fields[index] = value
            with self.subTest(field=index), self.assertRaises(rt.RuntimeTextFault):
                rt._lifetime(pack(), 1234)
            fields[index] = original


if __name__ == '__main__':
    unittest.main()
