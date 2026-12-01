# SPDX-License-Identifier: GPL-2.0-or-later
import gzip
import io
import os
from pathlib import Path
import resource
import select
import struct
import subprocess
import sys
import tempfile
import unittest

from tools.m1136_gziptoany import BLOCK, MAX_MEMBERS, stage_gzip


FILTER = Path(__file__).resolve().with_name('tools') / 'm1136_gziptoany.py'
COMMAND = (sys.executable, '-I', str(FILTER), '1', 'user', 'title', '1', '')
TOKEN = bytes(range(32))


class StrictCupsGzip(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = dict(os.environ, TMPDIR=str(self.root), CONTENT_TYPE='application/pdf',
                        CUPS_FILETYPE='document')
        self.env.pop('M1136_RENDER_TOKEN_FILE', None)

    def run_filter(self, data, *, file=False):
        argv = COMMAND
        if file:
            source = self.root / 'input.gz'
            source.write_bytes(data)
            argv += (str(source),)
            data = None
        return subprocess.run(argv, input=data, capture_output=True, env=self.env, timeout=5)

    def enable_token(self):
        path = self.root / 'token'
        path.write_bytes(TOKEN)
        path.chmod(0o640)
        self.env['M1136_RENDER_TOKEN_FILE'] = str(path)
        return path

    def test_members_and_both_cups_inputs_are_exact(self):
        first = os.urandom(160000)
        second = b'compressed' * 45000
        encoded = gzip.compress(first) + gzip.compress(b'') + gzip.compress(second)
        for file in (False, True):
            with self.subTest(file=file):
                run = self.run_filter(encoded, file=file)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(run.stdout, first + second)

    def test_incomplete_and_malformed_documents_never_publish_any_bytes(self):
        member = gzip.compress(b'first PDF member' * 16000)
        next_member = gzip.compress(b'next member' * 8000)
        bad_crc = next_member[:-8] + bytes([next_member[-8] ^ 1]) + next_member[-7:]
        invalid = {
            'plaintext': b'%PDF-1.4\n',
            'empty transport': b'',
            'first member trailer': member[:-1],
            'second member trailer': member + next_member[:-1],
            'second member CRC': member + bad_crc,
            'partial member header': member + b'\x1f\x8b',
            'trailing garbage': member + b'trailing garbage',
            'trailing zeroes': member + b'\0' * 8,
        }
        for name, data in invalid.items():
            with self.subTest(name=name):
                run = self.run_filter(data)
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertEqual(run.stdout, b'')

    def test_exact_limits_include_members_and_gzip_framing(self):
        # Decoded data crosses an output block; a final empty member still
        # needs to be parsed and verified at the exact decoded byte limit.
        first = b'x' * (BLOCK + 1)
        second = b'y' * 13
        encoded = gzip.compress(first) + gzip.compress(second) + gzip.compress(b'')
        exact = dict(max_compressed=len(encoded), max_decoded=len(first) + len(second), max_members=3)
        spool = io.BytesIO()
        self.assertEqual(stage_gzip(io.BytesIO(encoded), spool, **exact), exact['max_decoded'])
        self.assertEqual(spool.getvalue(), first + second)
        for setting, error in (('max_compressed', 'compressed byte'), ('max_decoded', 'decoded byte'),
                               ('max_members', 'member')):
            with self.subTest(setting=setting):
                limits = dict(exact)
                limits[setting] -= 1
                rejected_spool = io.BytesIO()
                with self.assertRaisesRegex(ValueError, f'gzip {error} limit exceeded'):
                    stage_gzip(io.BytesIO(encoded), rejected_spool, **limits)
                self.assertLessEqual(len(rejected_spool.getvalue()), limits['max_decoded'])

    def test_member_limit_in_filter_has_no_output(self):
        compressed = gzip.compress(b'visible content') + gzip.compress(b'') * MAX_MEMBERS
        for file in (False, True):
            with self.subTest(file=file):
                run = self.run_filter(compressed, file=file)
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertIn(b'gzip member limit exceeded', run.stderr)
                self.assertEqual(run.stdout, b'')

    def test_os_spool_write_failure_does_not_publish_partial_input(self):
        def cap_file_size():
            resource.setrlimit(resource.RLIMIT_FSIZE, (8192, 8192))

        encoded = gzip.compress(b'valid document' * (BLOCK * 2))
        run = subprocess.run(COMMAND, input=encoded, capture_output=True, env=self.env,
                             preexec_fn=cap_file_size, timeout=5)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn(b'Cannot decode complete CUPS gzip document', run.stderr)
        self.assertEqual(run.stdout, b'')
        self.assertEqual(list(self.root.iterdir()), [])

    def test_short_spool_write_aborts(self):
        class ShortSink:
            def write(self, payload):
                return max(0, len(payload) - 1)

        with self.assertRaisesRegex(OSError, 'Short write to CUPS gzip spool'):
            stage_gzip(io.BytesIO(gzip.compress(b'example')), ShortSink())

    @unittest.skipUnless(os.geteuid() == 0, 'requires an actual root-owned token')
    def test_only_pdf_document_gets_an_authenticated_header(self):
        self.enable_token()
        decoded = b'%PDF input\x00'
        encoded = gzip.compress(decoded)
        for content_type, file_type, expected in (
            ('application/pdf', 'document', b'M13G' + TOKEN + struct.pack('>Q', len(decoded)) + decoded),
            ('application/pdf', 'banner', decoded),
            ('application/vnd.cups-raster', 'document', decoded),
            ('application/vnd.cups-raw', 'document', decoded),
        ):
            with self.subTest(content_type=content_type, file_type=file_type):
                self.env.update(CONTENT_TYPE=content_type, CUPS_FILETYPE=file_type)
                run = self.run_filter(encoded)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(run.stdout, expected)

    @unittest.skipUnless(os.geteuid() == 0, 'requires an actual root-owned token')
    def test_over_budget_document_never_publishes_a_receipt(self):
        self.enable_token()
        compressed = gzip.compress(b'%PDF input') + gzip.compress(b'') * MAX_MEMBERS
        run = self.run_filter(compressed)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn(b'gzip member limit exceeded', run.stderr)
        self.assertEqual(run.stdout, b'')

    @unittest.skipUnless(os.geteuid() == 0, 'requires an actual root-owned token')
    def test_bad_token_never_publishes_a_header_or_a_payload(self):
        path = self.enable_token()
        path.chmod(0o644)
        encoded = gzip.compress(b'%PDF input')
        for malformed in ('wrong-mode', 'oversized', 'symlink'):
            with self.subTest(malformed=malformed):
                if malformed == 'oversized':
                    path.chmod(0o640)
                    path.write_bytes(TOKEN + b'x')
                elif malformed == 'symlink':
                    target = path.with_name('real-token')
                    path.rename(target)
                    target.write_bytes(TOKEN)
                    path.symlink_to(target)
                run = self.run_filter(encoded)
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertEqual(run.stdout, b'')

    def test_cancellation_while_waiting_for_eof_cleans_spool_without_output(self):
        member = gzip.compress(os.urandom(160000))
        with subprocess.Popen(COMMAND, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              env=self.env) as child:
            try:
                child.stdin.write(member)
                child.stdin.flush()
                readable, _, _ = select.select((child.stdout,), (), (), 0.15)
                self.assertFalse(readable, 'bytes exposed before original gzip EOF')
            finally:
                child.terminate()
                child.wait(timeout=5)
            self.assertEqual(child.stdout.read(), b'')
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
