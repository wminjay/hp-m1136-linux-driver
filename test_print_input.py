"""PGM file boundaries, complete offline jobs, private export and CLI failures."""
import hashlib
import json
import os
from pathlib import Path
import random
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from driver_reimplementation import print_export as export
from driver_reimplementation import print_input as inp
from driver_reimplementation.print_job import CODECS, PROLOGUE, build_job
from driver_reimplementation.print_render import GrayRaster, RenderPlan, render
from driver_reimplementation.print_zjs import MonoPage, WireFault, decode_stream


def pgm(data=b'\0\x7f\x80\xff', w=2, h=2):
    return f'P5\n{w} {h}\n255\n'.encode() + data


def settings(w=2, h=2):
    return MonoPage(w, h, 600, 600, 9, 7, 0, 0)


def plan():
    return RenderPlan(0, False, 0, 0, 'threshold', 128, 0, 0)


def prepare(inputs=None, **kw):
    args = dict(stripe_height=128, codec='two-line-at16', max_job_bytes=10000)
    args.update(kw)
    return inp.prepare_job((pgm(),) if inputs is None else inputs, settings(), plan(), **args)


class PgmTests(unittest.TestCase):
    def test_exact_header_pixels_and_original(self):
        raw = pgm()
        image = inp.parse_pgm(raw)
        self.assertIs(image.original, raw)
        self.assertEqual(image.raster, GrayRaster(2, 2, 2, 'top-down', raw[-4:]))
        self.assertEqual(raw[image.raster_offset:], image.raster.data)

    def test_every_possible_first_pixel_is_data(self):
        for value in range(256):
            pixel = bytes((value,))
            self.assertEqual(inp.parse_pgm(pgm(pixel, 1, 1)).raster.data, pixel)

    def test_all_single_byte_final_separators(self):
        for separator in inp.WHITESPACE:
            raw = b'P5\n2 1\n255' + bytes((separator,)) + b'#\n'
            self.assertEqual(inp.parse_pgm(raw).raster.data, b'#\n')

    def test_comments_and_header_whitespace_preserved(self):
        raw = b'P5\r\n# one\r\n\t2 \n# two\n1\v# three\r255\n\0\xff'
        image = inp.parse_pgm(raw)
        self.assertEqual(image.raster.data, b'\0\xff')
        self.assertEqual(image.original, raw)

    def test_crlf_not_heuristically_folded_at_raster_boundary(self):
        self.assertEqual(inp.parse_pgm(b'P5\n1 1\n255\r\n').raster.data, b'\n')
        with self.assertRaises(WireFault):
            inp.parse_pgm(b'P5\n1 1\n255\r\n\0')

    def test_no_comments_or_whitespace_stripping_inside_raster(self):
        data = b'# comment\n\r \t\0\xff'
        self.assertEqual(inp.parse_pgm(pgm(data, len(data), 1)).raster.data, data)
        with self.assertRaises(WireFault):
            inp.parse_pgm(b'P5\n1 1\n255\n# ignored?\n\0')

    def test_incomplete_or_extra_data_rejected(self):
        raw = pgm()
        for broken in (raw[:-1], raw + b'\n', raw + b'\0', raw + raw):
            with self.subTest(broken=broken), self.assertRaises(WireFault):
                inp.parse_pgm(broken)

    def test_every_truncated_prefix_rejected(self):
        raw = pgm()
        for size in range(len(raw)):
            with self.subTest(size=size), self.assertRaises(WireFault):
                inp.parse_pgm(raw[:size])

    def test_only_immutable_bytes(self):
        for raw in (bytearray(pgm()), memoryview(pgm()), None, 'P5'):
            with self.assertRaises(WireFault):
                inp.parse_pgm(raw)

    def test_bad_magic_and_token_syntax(self):
        for raw in (b'P2\n1 1\n255\n0', b'P6\n1 1\n255\n\0', b' P5\n1 1\n255\n\0',
                    b'P5#comment\n1 1\n255\n\0', b'P5\n+1 1\n255\n\0',
                    b'P5\n1x 1\n255\n\0', b'P5\n1#x\n1\n255\n\0',
                    b'P5\n1 1\n255#x\n\0', b'P5\n\xff 1\n255\n\0',
                    b'P5\n000001 1\n255\n\0'):
            with self.subTest(raw=raw), self.assertRaises(WireFault):
                inp.parse_pgm(raw)

    def test_no_maxval_scaling_or_sixteen_bit_input(self):
        for value in (0, 1, 15, 63, 254, 256, 65535):
            with self.assertRaises(WireFault):
                inp.parse_pgm(f'P5\n1 1\n{value}\n'.encode() + b'\0')

    def test_dimensions_and_declared_pixel_budget(self):
        for w, h in ((0, 1), (1, 0), (65536, 1), (65535, 65535)):
            with self.assertRaises(WireFault):
                inp.parse_pgm(pgm(b'\0', w, h))
        with patch.object(inp, 'MAX_SOURCE', 3), self.assertRaises(WireFault):
            inp.parse_pgm(pgm())

    def test_header_limit_inclusive_and_overflow(self):
        prefix, suffix = b'P5\n#', b'\n1 1\n255\n'
        raw = prefix + b'a' * (inp.MAX_HEADER - len(prefix) - len(suffix)) + suffix + b'\0'
        self.assertEqual(inp.parse_pgm(raw).raster_offset, inp.MAX_HEADER)
        with self.assertRaises(WireFault):
            inp.parse_pgm(raw[:4] + b'a' + raw[4:])
        with self.assertRaises(WireFault):
            inp.parse_pgm(b'P5\n#' + b'a' * inp.MAX_HEADER)

    def test_file_byte_budget_before_parsing(self):
        with patch.object(inp, 'MAX_FILE', 3), self.assertRaises(WireFault):
            inp.parse_pgm(pgm())

    def test_seeded_exact_files_and_one_byte_tail_failures(self):
        rng = random.Random(1136)
        for _ in range(100):
            w, h = rng.randrange(1, 25), rng.randrange(1, 20)
            pixels = rng.randbytes(w * h)
            raw = pgm(pixels, w, h)
            self.assertEqual(inp.parse_pgm(raw).raster.data, pixels)
            with self.assertRaises(WireFault):
                inp.parse_pgm(raw + b'\n')


class PrepareTests(unittest.TestCase):
    def test_all_codecs_match_existing_explicit_pipeline(self):
        for codec in CODECS:
            result = prepare(codec=codec)
            expected = render(GrayRaster(2, 2, 2, 'top-down', b'\0\x7f\x80\xff'),
                              settings(), plan(), stripe_height=128, codec=codec)
            self.assertEqual(result.rendered, (expected,))
            self.assertEqual(expected.raster.bitmap, b'\xc0\0\0\0' + b'\0' * 4)
            self.assertEqual(result.job, build_job((expected.raster,), max_job_bytes=10000))

    def test_page_order_and_whole_container_retention(self):
        inputs = (pgm(b'\0' * 4), pgm(b'\xff' * 4))
        result = prepare(inputs)
        self.assertEqual(tuple(image.original for image in result.inputs), inputs)
        self.assertNotEqual(result.rendered[0].raster.bitmap, result.rendered[1].raster.bitmap)
        chunks = decode_stream(result.job[len(PROLOGUE):])
        self.assertEqual(sum(c.kind == 2 for c in chunks), 2)
        self.assertEqual(chunks[-1].kind, 1)

    def test_count_and_container_types(self):
        for inputs in ((), [], [pgm()], (pgm(),) * 33, (bytearray(pgm()),)):
            with self.assertRaises(WireFault):
                prepare(inputs)
        self.assertEqual(len(prepare((pgm(),) * 32).inputs), 32)

    def test_all_pages_validated_before_render(self):
        with patch.object(inp, 'render') as renderer:
            for inputs in ((pgm(), pgm()[:-1]), (pgm(), pgm(b'\0' * 9, 3, 3))):
                with self.assertRaises(WireFault):
                    prepare(inputs)
            renderer.assert_not_called()

    def test_all_budgets_and_codec_preflight(self):
        with patch.object(inp, 'render') as renderer:
            for kw in (dict(codec='auto'), dict(stripe_height=0), dict(max_job_bytes=0)):
                with self.assertRaises(WireFault):
                    prepare(**kw)
            with patch.object(inp, 'MAX_INPUT_TOTAL', 1), self.assertRaises(WireFault):
                prepare()
            with patch.object(inp, 'MAX_SOURCE', 7), self.assertRaises(WireFault):
                prepare((pgm(), pgm()))
            with self.assertRaises(WireFault):
                inp.prepare_job((pgm(),) * 2, settings(32768, 2048), plan(),
                                stripe_height=128, codec='two-line-at16', max_job_bytes=10000)
            renderer.assert_not_called()

    def test_explicit_types_and_no_implicit_clipping(self):
        for s, p in ((None, plan()), (settings(), None), (settings(1, 2), plan()),
                     (settings(65535, 1), plan())):
            with self.assertRaises(WireFault):
                inp.prepare_job((pgm(),), s, p, stripe_height=128,
                                codec='two-line-at16', max_job_bytes=10000)

    def test_job_output_budget_and_determinism(self):
        result = prepare()
        self.assertEqual(prepare(max_job_bytes=len(result.job)).job, result.job)
        with self.assertRaises(WireFault):
            prepare(max_job_bytes=len(result.job) - 1)
        self.assertEqual(prepare(), result)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'input.pgm'
        self.source.write_bytes(pgm())
        self.output = self.root / 'bundle'

    def test_read_regular_bounded_and_short_reads(self):
        real_read = os.read
        with patch.object(export.os, 'read', side_effect=lambda fd, n: real_read(fd, min(2, n))):
            self.assertEqual(export.read_regular(self.source), pgm())
        with self.assertRaises(WireFault):
            export.read_regular(self.source, maximum=len(pgm()) - 1)

    def test_nonregular_inputs_rejected_before_open(self):
        link = self.root / 'link'
        link.symlink_to(self.source)
        fifo = self.root / 'fifo'
        os.mkfifo(fifo)
        with patch.object(export.os, 'open') as opened:
            for path in (self.root, link, fifo):
                with self.assertRaises(WireFault):
                    export.read_regular(path)
            opened.assert_not_called()

    def test_changed_file_is_not_a_snapshot(self):
        real_read = os.read
        changed = False
        def mutate(fd, n):
            nonlocal changed
            data = real_read(fd, n)
            if not changed:
                changed = True
                self.source.write_bytes(pgm() + b'\0')
            return data
        with patch.object(export.os, 'read', side_effect=mutate), self.assertRaises(WireFault):
            export.read_regular(self.source)

    def test_bundle_permissions_hashes_and_originals(self):
        result = prepare()
        manifest = export.export_bundle(result, self.output)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        self.assertEqual(json.loads((self.output / 'manifest.json').read_text()), manifest)
        for path in self.output.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        for name, facts in manifest['files'].items():
            data = (self.output / name).read_bytes()
            self.assertEqual(facts, {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
        self.assertEqual((self.output / 'page-001.input.pgm').read_bytes(), pgm())
        self.assertEqual((self.output / 'offline-only.job').read_bytes(), result.job)
        self.assertFalse(manifest['transport_attempted'])
        self.assertFalse(manifest['device_acceptance_verified'])
        self.assertTrue(manifest['gray_to_binary_is_lossy'])
        self.assertNotIn(str(self.source), json.dumps(manifest))

    def test_existing_file_directory_and_symlink_never_overwritten(self):
        self.output.mkdir()
        sentinel = self.output / 'sentinel'
        sentinel.write_bytes(b'KEEP')
        link = self.root / 'link'
        link.symlink_to(self.output, target_is_directory=True)
        for path in (self.output, sentinel, link):
            with self.assertRaises(FileExistsError):
                export.export_bundle(prepare(), path)
        self.assertEqual(sentinel.read_bytes(), b'KEEP')
        self.assertEqual(list(self.output.iterdir()), [sentinel])

    def test_short_ordinary_file_writes_complete(self):
        real_write = os.write
        with patch.object(export.os, 'write', side_effect=lambda fd, data: real_write(fd, data[:7])):
            export.export_bundle(prepare(), self.output)
        self.assertEqual((self.output / 'offline-only.job').read_bytes(), prepare().job)

    def test_zero_progress_leaves_partial_without_manifest(self):
        with patch.object(export.os, 'write', return_value=0), self.assertRaises(OSError):
            export.export_bundle(prepare(), self.output)
        self.assertTrue((self.output / 'page-001.input.pgm').exists())
        self.assertFalse((self.output / 'manifest.json').exists())

    def test_fsync_failure_preserves_evidence_not_success(self):
        with patch.object(export.os, 'fsync', side_effect=OSError('injected sync error')), self.assertRaises(OSError):
            export.export_bundle(prepare(), self.output)
        self.assertEqual((self.output / 'page-001.input.pgm').read_bytes(), pgm())
        self.assertFalse((self.output / 'manifest.json').exists())

    def test_readback_mismatch_detected(self):
        real_read = os.read
        def corrupt(fd, n):
            data = real_read(fd, n)
            return bytes((data[0] ^ 1,)) + data[1:] if data else data
        with patch.object(export.os, 'read', side_effect=corrupt), self.assertRaises(OSError):
            export.export_bundle(prepare(), self.output)
        self.assertFalse((self.output / 'manifest.json').exists())

    def test_final_directory_sync_failure_does_not_succeed(self):
        real_sync = os.fsync
        def fail_directory(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError('injected directory sync failure')
            real_sync(fd)
        with patch.object(export.os, 'fsync', side_effect=fail_directory), self.assertRaises(OSError):
            export.export_bundle(prepare(), self.output)
        self.assertTrue((self.output / 'manifest.json').exists())

    def test_interruption_propagates_without_retry(self):
        with patch.object(export.os, 'write', side_effect=KeyboardInterrupt) as writer:
            with self.assertRaises(KeyboardInterrupt):
                export.export_bundle(prepare(), self.output)
            self.assertEqual(writer.call_count, 1)
        self.assertFalse((self.output / 'manifest.json').exists())


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'input.pgm'
        self.source.write_bytes(pgm())
        self.output = self.root / 'bundle'

    def invoke(self, extra=(), *, inputs=None):
        command = [sys.executable, '-m', 'driver_reimplementation.print_export',
                   '--output-dir', str(self.output), '--width', '2', '--height', '2',
                   '--resolution-x', '600', '--resolution-y', '600', '--paper', '9',
                   '--source', '7', '--media', '0', '--toner-save', '0',
                   '--codec', 'two-line-at16', '--stripe-height', '128',
                   '--method', 'threshold', '--threshold', '128', *extra,
                   *(inputs if inputs is not None else [str(self.source)])]
        return subprocess.run(command, capture_output=True, text=True, timeout=20,
                              cwd=Path(__file__).resolve().parent)

    def test_cli_success_machine_summary_and_no_overwrite(self):
        first = self.invoke()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stderr, '')
        self.assertFalse(json.loads(first.stdout)['transport_attempted'])
        before = (self.output / 'offline-only.job').read_bytes()
        second = self.invoke()
        self.assertNotEqual(second.returncode, 0)
        self.assertEqual(second.stdout, '')
        self.assertEqual((self.output / 'offline-only.job').read_bytes(), before)

    def test_cli_invalid_file_no_output(self):
        self.source.write_bytes(pgm() + b'\n')
        result = self.invoke()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertFalse(self.output.exists())

    def test_cli_unknown_or_incompatible_options_no_output(self):
        for extra in (('--print',), ('--method', 'bayer4'), ('--max-job-bytes', '1'),
                      ('--rotation', '45'), ('--phase-x', '1'), ('--stripe-height', '0')):
            result = self.invoke(extra)
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertEqual(result.stdout, '')
            self.assertFalse(self.output.exists())

    def test_cli_fifo_and_excess_pages_rejected(self):
        fifo = self.root / 'fifo'
        os.mkfifo(fifo)
        for inputs in ([str(fifo)], [str(self.source)] * 33):
            result = self.invoke(inputs=inputs)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertFalse(self.output.exists())


class PublicReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name = os.environ.get('M1136_AT_REFERENCE_BIN')
        expected = os.environ.get('M1136_AT_REFERENCE_SHA256')
        if not name or not expected:
            raise RuntimeError('Explicit trusted reference executable/hash required')
        cls.exe = Path(name)
        if not cls.exe.is_absolute() or hashlib.sha256(cls.exe.read_bytes()).hexdigest() != expected:
            raise RuntimeError('Reference changed')

    def test_complete_file_pipeline_and_public_decoder(self):
        # An asymmetric real file container, independently specified binary rows.
        raw = b'P5\n# retained header\n3 2\n255\n' + bytes((0, 255, 127, 128, 254, 1))
        expected = b'\xa0\0\0\0\x20\0\0\0'
        for codec, mode in zip(CODECS, (0, 1, 2)):
            result = inp.prepare_job((raw,), settings(3, 2), plan(),
                                     stripe_height=1, codec=codec, max_job_bytes=10000)
            self.assertEqual(result.rendered[0].raster.bitmap, expected)
            def reference(request):
                p = subprocess.run([str(self.exe)], input=request + '\n', text=True,
                                   capture_output=True, timeout=20)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(p.stderr, '')
                return bytes.fromhex(p.stdout.strip())
            encoded = reference(f'E 32 2 1 {mode} ' + expected.hex())
            chunks = decode_stream(result.job[len(PROLOGUE):])
            bih = next(c.data for c in chunks if c.kind == 4)
            hid = b''.join(c.data for c in chunks if c.kind == 5)
            body_size = len(encoded) - 20
            self.assertEqual(bih + hid[:body_size], encoded)
            self.assertEqual(hid[body_size:], b'\0' * ((-body_size) % 16))
            self.assertEqual(reference(f'D 32 2 1 {mode} ' + encoded.hex()), expected)


if __name__ == '__main__':
    unittest.main()
