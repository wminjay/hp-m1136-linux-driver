# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline boot selection and USB guard tests."""
from contextlib import ExitStack, nullcontext, redirect_stderr
import io
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import m1136_legacy_guard as guard


class BootGuardTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.lease = folder / 'usb.lease'
        self.receipt = folder / 'cutover' / guard.mode.BOOT
        self.receipt.parent.mkdir()
        self.link = folder / guard.mode.TARGET
        stack.enter_context(patch.object(guard.mode, 'boot_links', return_value=[(self.link, 'test-target')]))
        self.links = stack.enter_context(patch.object(guard.mode, 'check_links'))
        stack.enter_context(patch.object(guard.mode, 'require_root_directory'))
        self.usb = stack.enter_context(patch.object(guard, 'usb_lease', return_value=nullcontext()))

    def call(self, *, independent=False):
        return guard.main((['--independent'] if independent else []) + [str(self.lease)])

    def reject(self, message, *, independent=False):
        stream = io.StringIO()
        with redirect_stderr(stream), self.assertRaises(SystemExit) as exit:
            self.call(independent=independent)
        self.assertEqual(exit.exception.code, 1)
        self.assertIn(message, stream.getvalue())

    def record(self, stack, mode=stat.S_IFREG | 0o600):
        self.receipt.write_text('{}')
        actual = Path.lstat

        def root_record(path):
            return SimpleNamespace(st_mode=mode, st_uid=0) if path == self.receipt else actual(path)

        stack.enter_context(patch.object(Path, 'lstat', root_record))

    def test_package_defaults_to_legacy_checks_and_temporary_independent_handoff(self):
        self.assertEqual(self.call(), 0)
        self.assertEqual(self.call(independent=True), 0)
        self.usb.assert_called_once_with(self.lease)
        self.links.assert_not_called()

    def test_unconfigured_boot_link_blocks_both_paths(self):
        self.link.symlink_to('missing-target')
        self.reject('no cutover receipt', independent=True)
        self.reject('boot mode blocks legacy')
        self.usb.assert_not_called()

    def test_independent_boot_validates_links_and_rejects_pending_lease(self):
        with ExitStack() as stack:
            self.record(stack)
            self.usb.side_effect = OSError('USB operation needs reconciliation')
            self.reject('USB operation needs reconciliation', independent=True)
        self.links.assert_called_once_with(complete=True, override=None)
        self.usb.assert_called_once_with(self.lease)

    def test_incomplete_boot_links_fail_before_lease_check(self):
        with ExitStack() as stack:
            self.record(stack)
            self.links.side_effect = ValueError('Incomplete independent startup configuration')
            self.reject('Incomplete independent startup configuration', independent=True)
            self.reject('boot mode blocks legacy')
        self.usb.assert_not_called()

    def test_invalid_receipt_rejects_independent_startup(self):
        with ExitStack() as stack:
            self.record(stack, mode=stat.S_IFLNK | 0o777)
            self.reject('Invalid independent startup receipt', independent=True)
        self.usb.assert_not_called()

    def test_conflicting_receipts_reject_independent_startup(self):
        with ExitStack() as stack:
            self.record(stack)
            self.receipt.with_name(guard.mode.RESTORING).touch()
            self.reject('Conflicting startup and restoration receipts', independent=True)
        self.usb.assert_not_called()

    def test_empty_lease_and_complete_policy_allow_independent_startup_only(self):
        with ExitStack() as stack:
            self.record(stack)
            self.assertEqual(self.call(independent=True), 0)
            self.reject('boot mode blocks legacy')
        self.usb.assert_called_once_with(self.lease)


if __name__ == '__main__':
    unittest.main()
