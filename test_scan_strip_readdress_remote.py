"""Offline ordinary-package readdressing and rejected input tests."""
import base64
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, call, patch

import test_scan_strip_package as model
from tools import scan_strip_package as package, scan_strip_readdress_remote as remote


STAMP = '20261201-000000-a131ce'
NAME = 'scan-strip-package-' + STAMP
IDENTITY = ('9' * 32, (1, 2, 3), (4, 5))


class Readdress(unittest.TestCase):
    def setUp(self):
        self.prior = model.StripPackage()
        self.prior.setUp()
        self.addCleanup(self.prior.doCleanups)
        self.original = self.prior.stage()
        self.previous = Path(self.original['directory'])
        self.pin = self.original['package_sha256']
        self.new = self.prior.parent / NAME
        self.plan = dict(self.original['plan'], address=19, output_name='scan-strip-run-' + STAMP)
        self.identity = Mock(return_value=IDENTITY)

    def run_stage(self, *, plan=None, prior_pin=None, files=None, name=NAME):
        return remote.readdress(self.previous, self.pin if prior_pin is None else prior_pin,
                                self.plan if plan is None else plan, name,
                                self.prior.files if files is None else files, read_only_identity=self.identity)

    def test_new_seal_changes_only_address_and_bound_output(self):
        old, old_files = package.read_verified(self.previous, self.pin)
        before = self.previous.stat()
        with patch('ctypes.CDLL') as native:
            ready = self.run_stage()
        native.assert_not_called()
        self.assertNotEqual(ready['package_sha256'], self.pin)
        self.assertEqual(ready, dict(stage='strip-capture-readdressed', directory=str(self.new),
                         package_sha256=ready['package_sha256'], plan=self.plan, previous_package_sha256=self.pin,
                         connection=[IDENTITY[0], list(IDENTITY[1]), list(IDENTITY[2])],
                         root_invocations=0, services_modified=False, native_library_loaded=False,
                         usb_opened=False, scan_started=False, execution_consumed=False, model_tests_run=0))
        updated, new_files = package.read_verified(self.new, ready['package_sha256'])
        self.assertEqual(new_files, old_files)
        self.assertEqual(updated, dict(old, plan=self.plan))
        self.assertEqual(package.verify(self.previous, self.pin), old)
        after = self.previous.stat()
        self.assertEqual((before.st_ino, before.st_mtime_ns, before.st_ctime_ns),
                         (after.st_ino, after.st_mtime_ns, after.st_ctime_ns))
        self.assertEqual(self.identity.call_args_list, [call(19), call(19)])
        self.assertFalse((self.prior.parent / self.plan['output_name']).exists())

    def test_rejects_same_address_extra_changes_or_wrong_name_before_identity(self):
        invalid = ((dict(self.plan, address=17), NAME),
                   (dict(self.plan, library_sha256='a' * 64), NAME),
                   (self.plan, self.previous.name),
                   (self.plan, NAME + '-alias'),
                   (self.plan, 'scan-strip-package-20261201-000001-e1ca64'))
        for plan, name in invalid:
            with self.subTest(plan=plan, name=name), self.assertRaises(ValueError):
                self.run_stage(plan=plan, name=name)
        self.identity.assert_not_called()
        self.assertFalse(self.new.exists())

    def test_rejects_bad_old_pin_bytes_or_preexisting_output(self):
        with self.assertRaisesRegex(ValueError, 'independently pinned'):
            self.run_stage(prior_pin='a' * 64)
        wrong_bytes = dict(self.prior.files, **{'tools/scan_strip_once.py': b'changed'})
        with self.assertRaisesRegex(ValueError, 'source bytes changed'):
            self.run_stage(files=wrong_bytes)
        output = self.prior.parent / self.plan['output_name']
        output.symlink_to(self.previous)
        with self.assertRaises(FileExistsError):
            self.run_stage()
        self.identity.assert_not_called()
        self.assertFalse(self.new.exists())
        self.assertTrue(output.is_symlink())

    def test_second_identity_change_leaves_no_executable_manifest(self):
        self.identity.side_effect = [IDENTITY, (*IDENTITY[:2], (4, 6))]
        with self.assertRaisesRegex(ValueError, 'USB connection changed'):
            self.run_stage()
        self.assertEqual(self.identity.call_args_list, [call(19), call(19)])
        self.assertTrue(self.new.is_dir())
        self.assertFalse((self.new / 'package.json').exists())
        package.verify(self.previous, self.pin)

    def test_readdressing_does_not_adopt_or_overwrite_prior_attempt(self):
        ready = self.run_stage()
        with self.assertRaises(FileExistsError):
            self.run_stage()
        self.assertEqual(package.verify(self.new, ready['package_sha256'])['plan'], self.plan)

    @unittest.skipUnless((os.geteuid(), os.getegid()) == (1000, 1000), 'requires ordinary UID/GID1000 fixture')
    def test_bootstrap_hashes_exact_source_before_importing(self):
        supplied = {name: base64.b64encode(data).decode('ascii') for name, data in self.prior.files.items()}
        with patch.object(remote, 'PARENT', self.prior.parent):
            self.assertEqual(remote._bootstrap_sources(self.previous, self.pin, supplied), self.prior.files)
            for pin, incoming in (('1' * 64, supplied),
                                  (self.pin, dict(supplied, **{'tools/scan_strip_once.py': 'YQ=='}))):
                with self.assertRaises(ValueError):
                    remote._bootstrap_sources(self.previous, pin, incoming)
