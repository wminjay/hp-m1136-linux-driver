# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the private renderer wrapper with a synthetic downstream process."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest


SOURCE = Path(__file__).with_name('m1136_gstoraster.py')
TOKEN = bytes(range(32))
EMPTY = b'M13E' + TOKEN


@unittest.skipUnless(os.geteuid() == 0, 'the trusted token must be owned by root')
class EmptyDocumentRelay(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.token = self.root / 'run/m1136-independent-cups/render-token'
        self.token.parent.mkdir(parents=True)
        self.token.write_bytes(TOKEN)
        self.token.chmod(0o640)
        self.entered = self.root / 'renderer-entered'
        self.renderer = self.root / 'renderer'
        self.renderer.write_text("""#!/usr/bin/python3
import sys
from pathlib import Path
Path(__file__).with_name('renderer-entered').touch()
if sys.argv[3] == 'early-exit':
    raise SystemExit(0)
data = Path(sys.argv[-1]).read_bytes() if len(sys.argv) == 7 else sys.stdin.buffer.read()
sys.stdout.buffer.write(data)
""", encoding='utf-8')
        self.renderer.chmod(0o755)
        entry = self.root / 'usr/lib/m1136-independent/cups/filter/gstoraster'
        entry.parent.mkdir(parents=True)
        self.assertIn("RENDERER = '/usr/lib/cups/filter/gstoraster'", SOURCE.read_text())
        entry.write_text(SOURCE.read_text().replace(
            "RENDERER = '/usr/lib/cups/filter/gstoraster'", f'RENDERER = {str(self.renderer)!r}'), encoding='utf-8')
        entry.chmod(0o755)
        self.entry = entry

    def run_filter(self, data, *, mime='application/pdf', filetype='document', filename=None):
        args = [self.entry, '1', 'user', 'test-job', '1', '']
        if filename:
            args.append(filename)
        env = dict(os.environ, CUPS_FILETYPE=filetype, CONTENT_TYPE=mime)
        return subprocess.run(args, env=env, input=data, capture_output=True, timeout=5)

    def test_trusted_empty_bypasses_renderer(self):
        result = self.run_filter(EMPTY)
        self.assertEqual((result.returncode, result.stdout), (0, EMPTY))
        self.assertFalse(self.entered.exists())

    def test_invalid_empty_fails_closed(self):
        wrong = b'M13E' + b'\xff' * 32
        for value in (wrong, EMPTY[:-1], EMPTY + b'extra'):
            with self.subTest(value=value):
                result = self.run_filter(value)
                self.assertEqual((result.returncode, result.stdout), (1, b''))
                self.assertFalse(self.entered.exists())
        self.token.chmod(0o644)
        result = self.run_filter(EMPTY)
        self.assertEqual((result.returncode, result.stdout), (1, b''))
        self.assertFalse(self.entered.exists())
        other = self.token.with_suffix('.moved')
        self.token.rename(other)
        other.chmod(0o640)
        self.token.symlink_to(other)
        result = self.run_filter(EMPTY)
        self.assertEqual((result.returncode, result.stdout), (1, b''))
        self.assertFalse(self.entered.exists())

    def test_stream_preserves_prefix_and_every_byte(self):
        source = b'%PDF-1.6\n' + bytes(range(256)) * 2048
        result = self.run_filter(source)
        self.assertTrue(self.entered.exists())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, source + TOKEN)

    def test_only_original_pdf_document_stdin_relays(self):
        source = self.root / 'input'
        source.write_bytes(EMPTY)
        for options in ({'mime': 'application/vnd.cups-pdf'}, {'mime': 'text/plain'},
                        {'filetype': 'banner'}, {'filename': str(source)}):
            with self.subTest(options=options):
                self.entered.unlink(missing_ok=True)
                result = self.run_filter(EMPTY, **options)
                self.assertEqual((result.returncode, result.stdout), (0, EMPTY + TOKEN))
                self.assertTrue(self.entered.exists())

    def pipe_filter(self, title):
        return subprocess.Popen([self.entry, '1', 'user', title, '1', ''],
                                env=dict(os.environ, CUPS_FILETYPE='document', CONTENT_TYPE='application/pdf'),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_cancel_while_waiting_for_receipt(self):
        with self.pipe_filter('interrupted') as process:
            process.stdin.write(EMPTY[:-1])
            process.stdin.flush()
            # Keep stdin open. Cancellation must wake the look-ahead even if
            # the producer never sends a closing byte or EOF.
            time.sleep(0.2)
            process.terminate()
            self.assertEqual(process.wait(timeout=3), 1)
            self.assertEqual(process.stdout.read(), b'')
            self.assertFalse(self.entered.exists())

    def test_early_renderer_exit_without_eof_is_not_success(self):
        with self.pipe_filter('early-exit') as process:
            process.stdin.write(b'%PDF')
            process.stdin.flush()
            self.assertEqual(process.wait(timeout=3), 1)
            self.assertEqual(process.stdout.read(), b'')
            self.assertTrue(self.entered.exists())


if __name__ == '__main__':
    unittest.main()
