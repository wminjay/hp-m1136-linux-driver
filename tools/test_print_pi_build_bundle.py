#!/usr/bin/env python3
"""Local-only tests for stage-B packaging/boundaries. No Pi or user documents."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import print_pi_build_check as runner
import prepare_print_pi_bundle as builder
from inspect_print_usb import ALLOWED


class BundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='m1136-stage-b-tests-')
        cls.base = Path(cls.temp.name)
        cls.report = builder.prepare(cls.base/'original')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.root = self.base/self._testMethodName
        shutil.copytree(self.base/'original/bundle', self.root)
        self.sha = self.report['manifest_sha256']

    def verify(self):
        return runner.verify_bundle(self.root, self.sha)

    def update_manifest(self, change):
        path = self.root/'manifest.json'
        manifest = json.loads(path.read_text())
        change(manifest)
        path.write_text(json.dumps(manifest))
        self.sha = runner.digest(path)

    def test_roundtrip(self):
        self.assertEqual(set(self.verify()['files']), runner.FILES)
        self.assertFalse(self.report['pi_contacted'])
        self.assertFalse(self.report['user_documents_read_or_included'])

    def test_archive_exact_regular_members(self):
        with tarfile.open(self.report['archive']) as archive:
            self.assertEqual({m.name for m in archive.getmembers()}, {'bundle/'+n for n in runner.FILES | {'manifest.json'}})
            self.assertTrue(all(m.isreg() and m.mode == 0o600 for m in archive.getmembers()))

    def test_missing_source(self):
        (self.root/'tools/print_usb_fake.c').unlink()
        with self.assertRaises(ValueError): self.verify()

    def test_extra_directory(self):
        (self.root/'scans').mkdir()
        with self.assertRaises(ValueError): self.verify()

    def test_extra_file(self):
        (self.root/'unlisted.txt').write_text('not permitted')
        with self.assertRaises(ValueError): self.verify()

    def test_changed_source(self):
        with (self.root/'test_print_usb_linux.c').open('a') as f: f.write('\n')
        with self.assertRaises(ValueError): self.verify()

    def test_symlink_file(self):
        path = self.root/'test_print_usb_linux.c'; path.unlink()
        path.symlink_to(self.base/'original/bundle/test_print_usb_linux.c')
        with self.assertRaises(ValueError): self.verify()

    def test_symlink_directory(self):
        shutil.rmtree(self.root/'tools')
        (self.root/'tools').symlink_to(self.base/'original/bundle/tools', target_is_directory=True)
        with self.assertRaises(ValueError): self.verify()

    def test_hardlink(self):
        path = self.root/'test_print_usb_linux.c'; path.unlink()
        path.hardlink_to(self.base/'original/bundle/test_print_usb_linux.c')
        try:
            with self.assertRaises(ValueError): self.verify()
        finally:
            path.unlink()  # Keep shared baseline a single-link file for later tests.

    def test_manifest_tamper(self):
        with (self.root/'manifest.json').open('a') as f: f.write(' ')
        with self.assertRaises(ValueError): self.verify()

    def test_invalid_digest(self):
        self.sha = 'not-a-hash'
        with self.assertRaises(ValueError): self.verify()

    def test_manifest_allowlist(self):
        self.update_manifest(lambda m: m['files'].update({'../outside': {'bytes': 0, 'sha256': '0'*64}}))
        with self.assertRaises(ValueError): self.verify()

    def test_self_consistent_wrong_fixture(self):
        path = self.root/'fixtures/offline-synthetic.job'
        data = bytearray(path.read_bytes()); data[0] ^= 1; path.write_bytes(data)
        self.update_manifest(lambda m: m['files']['fixtures/offline-synthetic.job'].update(sha256=runner.digest(path)))
        with self.assertRaises(ValueError): self.verify()

    def test_no_output_overwrite(self):
        with self.assertRaises(ValueError): builder.prepare(self.base/'original')

    def test_preview_never_starts_process(self):
        args = ['runner', str(self.root), '--manifest-sha256', self.sha]
        with patch.object(sys, 'argv', args), patch.object(subprocess, 'run', side_effect=AssertionError('Unexpected execution')), contextlib.redirect_stdout(io.StringIO()) as out:
            runner.main()
        self.assertFalse(json.loads(out.getvalue())['subprocesses_started'])

    def test_execute_refuses_non_linux_before_output(self):
        target = self.base/'must-not-create'
        with patch.object(runner.platform, 'system', return_value='Darwin'), patch.object(subprocess, 'run', side_effect=AssertionError('Unexpected execution')):
            with self.assertRaises(ValueError): runner.execute(self.root, target, self.sha)
        self.assertFalse(target.exists())


class StaticBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.defined = '\n'.join('00010000 T '+name for name in sorted(runner.USB_SYMBOLS | {'pu_test_clock'}))
        self.undefined = '         U malloc\n         U free\n'
        self.dynamic = ' 0x00000001 (NEEDED) Shared library: [libc.so.6]\n'
        self.header = ' Class: ELF32\n Data: 2\'s complement, little endian\n Machine: ARM\n Flags: Version5 EABI, hard-float ABI\n'
        self.attributes = ' Tag_CPU_arch: v6\n'

    def audit(self):
        return runner.audit_fake(self.defined, self.undefined, self.dynamic)

    def test_fake_audit_accepts(self):
        self.assertEqual(self.audit(), ['libc.so.6'])
        self.assertEqual(runner.USB_SYMBOLS, ALLOWED)

    def test_missing_strong_definition(self):
        self.defined = self.defined.replace(' T libusb_init', ' W libusb_init')
        with self.assertRaises(ValueError): self.audit()

    def test_extra_usb_definition(self):
        self.defined += '\n00010000 T libusb_reset_device'
        with self.assertRaises(ValueError): self.audit()

    def test_missing_fake_clock(self):
        self.defined = self.defined.replace(' T pu_test_clock', ' T something_else')
        with self.assertRaises(ValueError): self.audit()

    def test_undefined_usb(self):
        self.undefined += '         U libusb_init\n'
        with self.assertRaises(ValueError): self.audit()

    def test_real_library_dependency(self):
        self.dynamic += ' (NEEDED) Shared library: [libusb-1.0.so.0]\n'
        with self.assertRaises(ValueError): self.audit()

    def test_unknown_library_dependency(self):
        self.dynamic += ' (NEEDED) Shared library: [libunexpected.so]\n'
        with self.assertRaises(ValueError): self.audit()

    def test_search_path(self):
        self.dynamic += ' (RUNPATH) Library runpath: [/tmp/unknown]\n'
        with self.assertRaises(ValueError): self.audit()

    def test_empty_dependencies(self):
        self.dynamic = ''
        with self.assertRaises(ValueError): self.audit()

    def test_armv6_accepted(self):
        runner.audit_arm(self.header, self.attributes)

    def test_armv7_rejected(self):
        with self.assertRaises(ValueError): runner.audit_arm(self.header, ' Tag_CPU_arch: v7\n')

    def test_64bit_rejected(self):
        with self.assertRaises(ValueError): runner.audit_arm(self.header.replace('ELF32', 'ELF64'), self.attributes)

    def test_production_execution_rejected(self):
        for suffix in ([], ['--help'], ['--execute']):
            with self.assertRaises(ValueError):
                runner.permitted_command(['/tmp/production-build-only/m1136-print-usb', *suffix], {'/tmp/fake-tests', '/tmp/fake-cli'})

    def test_only_audited_fake_execution_allowed(self):
        runner.permitted_command(['/tmp/fake-cli', '--help'], {'/tmp/fake-cli'})
        with self.assertRaises(ValueError): runner.permitted_command(['/tmp/fake-cli'], set())
        with self.assertRaises(ValueError): runner.permitted_command(['/usr/bin/systemctl', 'stop', 'cups'], set())


if __name__ == '__main__':
    unittest.main(verbosity=2)
