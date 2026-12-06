# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline service-transition model for the printpi cutover."""
from contextlib import contextmanager, ExitStack
from copy import deepcopy
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import m1136_cutover as cutover


class CutoverTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(cutover, 'CONTROL', self.directory))
        self.journal = self.directory / cutover.ORIGINAL
        self.original = ('cups.socket', 'cups.service')
        self.rows = {
            unit: dict(UnitFileState='enabled', FragmentPath=f'/lib/systemd/system/{unit}', DropInPaths='',
                       ActiveState='active' if unit in self.original else 'inactive', LoadState='loaded')
            for unit in cutover.UNITS
        }
        self.actions = []
        self.fail_start = False
        self.held = False
        for name, kwargs in (
            ('snapshot', dict(side_effect=lambda **_: deepcopy(self.rows))),
            ('change', dict(side_effect=self.change)),
            ('check_independent_setup', dict(return_value=(7, None))),
            ('require_unclaimed', {}),
            ('wait_for_independent', {}),
            ('independent_idle', {}),
            ('require_empty_spool', {}),
            ('usb_lease', dict(side_effect=self.lease)),
        ):
            setattr(self, name, stack.enter_context(patch.object(cutover, name, **kwargs)))
        self.survey = stack.enter_context(patch.object(cutover.legacy_status, 'survey'))
        self.boot = stack.enter_context(patch.object(cutover.recovery, 'current_boot_id', return_value='narrow-boot-fixture'))
        stack.enter_context(patch.object(cutover.recovery, 'root_receipt',
                                         side_effect=lambda directory, name: ((directory / name).read_bytes(), 0)))
        stack.enter_context(patch.object(cutover.m1136_network, 'read_profile', return_value=None))
        self.systemd = self.directory / 'systemd'
        (self.systemd / 'multi-user.target.wants').mkdir(parents=True)
        stack.enter_context(patch.object(cutover.mode, 'SYSTEMD', self.systemd))
        stack.enter_context(patch.object(cutover.mode, 'OWNER', os.getuid()))
        stack.enter_context(patch.object(cutover.mode, 'require_root_directory'))
        stack.enter_context(patch.object(cutover.mode, 'link_matches',
                                         side_effect=lambda path, target: path.is_symlink() and
                                         str(path.readlink()) == target))
        stack.enter_context(patch.object(cutover, 'reload_manager', side_effect=self.reload))
        self.avahi = self.directory / 'avahi'
        self.avahi.mkdir()
        stack.enter_context(patch.object(cutover, 'LEGACY_AVAHI', self.avahi / 'hp-m1136-airprint.service'))
        stack.enter_context(patch.object(cutover, 'LEGACY_AVAHI_BACKUP', self.avahi / '.m1136-cutover-legacy-airprint'))

    def reload(self):
        for unit in cutover.LEGACY:
            masked = (self.systemd / unit).is_symlink()
            self.rows[unit].update(LoadState='masked' if masked else 'loaded',
                                   UnitFileState='masked' if masked else 'enabled')

    @contextmanager
    def lease(self, path):
        self.assertEqual(path, cutover.recovery.LEASE)
        self.assertFalse(self.held)
        self.held = True
        try:
            yield
        finally:
            self.held = False

    def change(self, verb, units):
        if not units:
            return
        self.assertTrue(self.journal.exists())
        self.actions.append((verb, units, self.held))
        if verb == 'start' and units == cutover.INDEPENDENT and self.fail_start:
            self.rows[units[0]]['ActiveState'] = 'active'
            self.rows[units[1]]['ActiveState'] = 'failed'
            raise subprocess.CalledProcessError(1, ['systemctl'])
        for unit in units:
            self.rows[unit]['ActiveState'] = 'active' if verb == 'start' else 'inactive'

    def units_active(self):
        return cutover.active(self.rows)

    def test_activate_then_restore_original_service_set(self):
        self.assertEqual(cutover.activate()['result'], 'independent-active')
        self.assertEqual(self.units_active(), cutover.INDEPENDENT)
        self.survey.assert_called_once_with(scanner_inactive=True)
        self.require_unclaimed.assert_called_once_with(7)
        self.assertEqual(cutover.rollback()['result'], 'legacy-restored')
        self.assertEqual(self.units_active(), self.original)
        self.assertEqual(self.actions, [
            ('stop', tuple(reversed(self.original)), True),
            ('start', cutover.INDEPENDENT, True),
            ('stop', cutover.INDEPENDENT, True),
            ('start', self.original, False),
        ])
        self.assertFalse(self.journal.exists())
        self.assertEqual(len(list(self.directory.glob('restored-*.json'))), 1)

    def test_legacy_avahi_airprint_is_displaced_and_restored_with_same_inode(self):
        legacy_xml = b'<service-group><name>Legacy</name></service-group>\n'
        target = self.avahi / 'hp-m1136-airprint.service'
        backup = self.avahi / '.m1136-cutover-legacy-airprint'
        target.write_bytes(legacy_xml)
        target.chmod(0o644)
        original_inode = target.lstat().st_ino
        self.assertEqual(cutover.activate()['result'], 'independent-active')
        self.assertFalse(target.exists())
        self.assertTrue(backup.exists())
        self.assertEqual(cutover.rollback()['result'], 'legacy-restored')
        self.assertTrue(target.exists())
        self.assertFalse(backup.exists())
        self.assertEqual(target.lstat().st_ino, original_inode)
        self.assertEqual(target.read_bytes(), legacy_xml)

    def test_legacy_survey_rejection_never_stops_any_service(self):
        self.survey.side_effect = ValueError('scanner busy')
        with self.assertRaisesRegex(ValueError, 'scanner busy'):
            cutover.activate()
        self.assertFalse(self.journal.exists())
        self.assertFalse(self.actions)

    def test_partial_start_is_stopped_under_lease_before_legacy_guard_runs(self):
        self.fail_start = True
        with self.assertRaisesRegex(ValueError, 'legacy services restored'):
            cutover.activate()
        self.assertEqual(self.units_active(), self.original)
        self.assertFalse(self.journal.exists())
        self.assertEqual(self.actions[-3:], [
            ('stop', cutover.INDEPENDENT[:1], True),
            ('reset-failed', cutover.INDEPENDENT[1:], True),
            ('start', self.original, False),
        ])

    def test_failed_readiness_uses_same_partial_start_cleanup(self):
        self.wait_for_independent.side_effect = ValueError('scanner status unknown')
        with self.assertRaisesRegex(ValueError, 'legacy services restored'):
            cutover.activate()
        self.assertEqual(self.actions[-2:], [('stop', cutover.INDEPENDENT, True), ('start', self.original, False)])

    def test_rollback_does_not_stop_independent_while_work_is_pending(self):
        cutover.activate()
        self.independent_idle.side_effect = ValueError('scanner busy')
        with self.assertRaisesRegex(ValueError, 'scanner busy'):
            cutover.rollback()
        self.assertTrue(self.journal.exists())
        self.assertEqual(self.units_active(), cutover.INDEPENDENT)
        self.assertEqual(len(self.actions), 2)

    def test_rollback_after_interrupted_stop_restores_legacy(self):
        cutover.activate()
        self.rows[cutover.INDEPENDENT[0]]['ActiveState'] = 'inactive'
        self.rows[cutover.INDEPENDENT[1]]['ActiveState'] = 'inactive'
        self.rows['cups.socket']['ActiveState'] = 'active'
        cutover.rollback()
        self.assertEqual(self.units_active(), self.original)
        self.assertEqual(self.actions[-1], ('start', ('cups.service',), False))

    def test_pending_document_after_stop_retains_restoration_receipt(self):
        cutover.activate()
        self.require_empty_spool.side_effect = (None, ValueError('independent document'))
        with self.assertRaisesRegex(ValueError, 'independent document'):
            cutover.rollback()
        self.assertFalse(self.units_active())
        self.assertTrue(self.journal.exists())

    def test_rollback_refuses_service_file_changes_and_another_boot(self):
        cutover.activate()
        self.rows['cups.socket']['UnitFileState'] = 'disabled'
        with self.assertRaisesRegex(ValueError, 'configuration changed'):
            cutover.rollback()
        self.boot.return_value = 'different-boot'
        with self.assertRaisesRegex(ValueError, 'another boot'):
            cutover.rollback()
        self.assertEqual(len(self.actions), 2)

    def test_promotion_and_reversal_across_reboot_preserve_prior_enablement(self):
        original_link = self.systemd / 'multi-user.target.wants' / 'cups.service'
        original_link.symlink_to('/lib/systemd/system/cups.service')
        cutover.activate()
        self.assertEqual(cutover.enable_on_boot()['result'], 'independent-enabled-on-boot')
        self.assertEqual(len(self.actions), 2, 'promoting should not restart services')
        cutover.mode.check_links(complete=True)
        self.boot.return_value = 'next-boot'
        self.assertEqual(cutover.disable_on_boot()['result'], 'legacy-boot-restored')
        cutover.mode.check_links(fresh=True)
        self.assertEqual(str(original_link.readlink()), '/lib/systemd/system/cups.service')
        self.assertEqual(self.units_active(), self.original)
        self.assertEqual(self.actions[-1], ('start', self.original, False))
        self.assertFalse(self.journal.exists())

    def test_promotion_declines_a_preexisting_legacy_override(self):
        cutover.activate()
        override = self.systemd / 'cups.service'
        override.write_text('[Unit]\nDescription=Local CUPS\n')
        with self.assertRaisesRegex(ValueError, 'Unexpected systemd boot link'):
            cutover.enable_on_boot()
        self.assertTrue(override.is_file())
        self.assertFalse((self.directory / cutover.mode.BOOT).exists())

    def local_airsane(self):
        path = self.systemd / cutover.mode.OVERRIDE
        path.write_text('[Service]\nExecStart=/opt/local/airsaned\n')
        path.chmod(0o640)
        self.rows[cutover.mode.OVERRIDE]['FragmentPath'] = str(path)
        return path

    def test_local_airsane_keeps_its_original_file_inode_and_mode_after_rollback(self):
        path = self.local_airsane()
        initial = cutover.mode.override_identity(path)
        cutover.activate()
        cutover.enable_on_boot()
        self.assertTrue(path.is_symlink())
        self.assertEqual(cutover.mode.override_identity(cutover.mode.override_backup()), initial)
        cutover.mode.check_links(complete=True)
        self.boot.return_value = 'next-boot'
        cutover.disable_on_boot()
        self.assertEqual(cutover.mode.override_identity(path), initial)
        self.assertFalse(cutover.mode.override_backup().exists())

    def test_local_airsane_move_interrupted_before_mask_is_reversible(self):
        path = self.local_airsane()
        initial = cutover.mode.override_identity(path)
        cutover.activate()

        def partial(override):
            self.assertEqual(initial, override)
            path.rename(cutover.mode.override_backup())
            raise OSError('interrupted before AirSane mask')

        with patch.object(cutover.mode, 'enable_links', side_effect=partial), self.assertRaisesRegex(
                OSError, 'interrupted before AirSane mask'):
            cutover.enable_on_boot()
        self.rows[cutover.mode.OVERRIDE]['LoadState'] = 'not-found'
        self.boot.return_value = 'next-boot'
        for unit in cutover.INDEPENDENT:
            self.rows[unit]['ActiveState'] = 'inactive'
        cutover.disable_on_boot()
        self.assertEqual(cutover.mode.override_identity(path), initial)
        self.assertEqual(self.units_active(), self.original)

    def test_local_airsane_backup_tamper_refuses_rollback(self):
        self.local_airsane()
        cutover.activate()
        cutover.enable_on_boot()
        cutover.mode.override_backup().write_text('[Service]\nExecStart=/usr/bin/false\n')
        with self.assertRaisesRegex(ValueError, 'Unexpected legacy AirSane backup'):
            cutover.disable_on_boot()
        self.assertEqual(self.units_active(), cutover.INDEPENDENT)

    def test_partial_promotion_can_be_reversed_without_restarting_independent(self):
        cutover.activate()
        boot_links = cutover.mode.boot_links()
        path, target = boot_links[0]

        def partial(override):
            self.assertIsNone(override)
            path.symlink_to(target)
            raise OSError('power loss before publishing boot link')

        with patch.object(cutover.mode, 'enable_links', side_effect=partial), self.assertRaisesRegex(
                OSError, 'power loss'):
            cutover.enable_on_boot()
        self.reload()
        self.boot.return_value = 'next-boot'
        for unit in cutover.INDEPENDENT:
            self.rows[unit]['ActiveState'] = 'inactive'
        cutover.disable_on_boot()
        self.assertEqual(self.actions[-1], ('start', self.original, False))
        cutover.mode.check_links(fresh=True)

    def test_reversal_resumes_after_losing_power_before_legacy_start(self):
        cutover.activate()
        cutover.enable_on_boot()
        def interrupted_start(verb, units):
            if verb == 'start':
                raise OSError('interrupted')
            self.change(verb, units)

        with patch.object(cutover, 'change', side_effect=interrupted_start):
            with self.assertRaisesRegex(OSError, 'interrupted'):
                cutover.disable_on_boot()
        self.assertTrue((self.directory / cutover.mode.RESTORING).is_file())
        self.boot.return_value = 'third-boot'
        self.rows['cups.path']['ActiveState'] = 'active'
        cutover.disable_on_boot()
        self.assertEqual(self.units_active(), ('cups.socket', 'cups.path', 'cups.service'))


class ServiceReadinessTests(unittest.TestCase):
    def test_cli_selects_root_working_directory_for_legacy_status(self):
        with tempfile.TemporaryDirectory() as path, ExitStack() as stack:
            stack.enter_context(patch.object(cutover, 'CONTROL', Path(path)))
            stack.enter_context(patch.object(cutover.os, 'uname', return_value=SimpleNamespace(
                sysname='Linux', nodename='printpi', machine='armv6l')))
            stack.enter_context(patch.object(cutover.os, 'geteuid', return_value=0))
            stack.enter_context(patch.object(cutover.os, 'fstat', return_value=SimpleNamespace(
                st_uid=0, st_mode=stat.S_IFDIR | 0o700)))
            chdir = stack.enter_context(patch.object(cutover.os, 'chdir'))

            def activate():
                chdir.assert_called_once_with('/')
                return {}

            stack.enter_context(patch.object(cutover, 'activate', side_effect=activate))
            stack.enter_context(patch('builtins.print'))
            self.assertEqual(cutover.main(['activate']), 0)

    def test_checks_the_local_queue_and_scan_endpoints(self):
        rows = dict.fromkeys(cutover.INDEPENDENT, {'ActiveState': 'active'})
        status = (
            b"<scan:ScannerStatus xmlns:scan='http://schemas.hp.com/imaging/escl/2011/05/03' "
            b"xmlns:pwg='http://www.pwg.org/schemas/2010/12/sm'>"
            b"<pwg:Version>2.0</pwg:Version><pwg:State>Idle</pwg:State><scan:Jobs/>"
            b"</scan:ScannerStatus>"
        )
        with patch.object(cutover, 'command', side_effect=(
                b'', b'device for M1136Independent: m1136usb:/printer\n', status)) as command:
            cutover.independent_idle(rows, None, require_queue=True)
        endpoints = [call.args for call in command.call_args_list]
        self.assertEqual(endpoints[0], ('/usr/bin/lpstat', '-h', cutover.CUPS_SOCKET, '-W', 'not-completed', '-o'))
        self.assertEqual(endpoints[2][-3:], ('--unix-socket', cutover.SCAN_SOCKET,
                                           'http://localhost/eSCL/ScannerStatus'))

    def test_unknown_independent_scan_state_stops_the_cutover(self):
        rows = dict.fromkeys(cutover.INDEPENDENT, {'ActiveState': 'active'})
        with patch.object(cutover, 'command', side_effect=(b'', b'incomplete')), self.assertRaisesRegex(
                ValueError, 'scanner reports work or unknown'):
            cutover.independent_idle(rows, None)


if __name__ == '__main__':
    unittest.main()
