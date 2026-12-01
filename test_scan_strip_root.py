from contextlib import ExitStack, nullcontext
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from tools import scan_strip_root as root


class RootWindowTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.boot = 'a' * 32
        self.port = (80, 17)
        self.interfaces = (((80, 18), (80, 19), (80, 20)), None)
        self.connection = (self.boot, (70, 15, 189), self.port)
        self.census = dict(node_identity=(*self.connection[1], 45), scan_port_identity=self.port,
                           scan_interface_identity=self.interfaces)
        self.original = set(root.window.UNITS[:3])
        self.units = {name: self.row(name in self.original) for name in root.window.UNITS}
        self.stub(root.window, 'snapshot', side_effect=lambda: {name: row.copy() for name, row in self.units.items()})
        self.control = self.stub(root.window, 'control', side_effect=self.action)
        self.wait = self.stub(root.window, 'wait_owned', return_value=0)
        self.stub(root.scan_capture_package, 'kernel_boot_id', return_value=self.boot)
        self.stub(root.live, 'survey', return_value={'queue_coverage': 'pinned-cups-2.4.2-valid-active-job-list'})
        self.stub('tools.scan_sane_1200.connection', return_value=self.connection)
        self.stub(root.issue, 'scan_interface_identity', return_value=(self.port, self.interfaces))
        self.independent = self.stub(root, 'independent_idle', return_value={})
        self.holders = self.stub(root.issue, 'device_holders', return_value=self.census)
        self.verify = self.stub(root.scan_strip_verify, 'verify', return_value={'classification': 'known-normal'})
        self.lease = Mock()
        self.lease.identity = (50, 7)
        self.lease.clear.side_effect = nullcontext
        self.lease.pending.return_value = 'scan'
        self.consume = Mock(return_value={'record_sha256': 'd' * 64})
        self.child = Mock()
        self.spawn = Mock(return_value=self.child)
        self.journal = Mock(usable=True)
        self.files = {}
        for name, raw in (('child.stdout', b'child output'), ('child.stderr', b'')):
            file = self.stack.enter_context(tempfile.TemporaryFile())
            file.write(raw)
            file.flush()
            self.files[name] = file.fileno()
        self.journal.create.side_effect = self.files.__getitem__

    def stub(self, module, name=None, **kwargs):
        mock = patch(module, **kwargs) if name is None else patch.object(module, name, **kwargs)
        return self.stack.enter_context(mock)

    def row(self, active, invocation='1' * 32):
        return dict(ActiveState='active' if active else 'inactive', InvocationID=invocation if active else '',
                    **dict.fromkeys(root.UNIT_PROPERTIES, 'fixed'))

    def action(self, verb, name):
        self.units[name] = self.row(verb == 'start', '2' * 32)
        return root.OK

    def run_window(self, **options):
        plan = dict(address=10, qualification={}, capture={}, library_sha256='b' * 64)
        return root._maintain(plan, 'a' * 64, Path('/fixture'), 'empty', self.lease, self.journal,
                              self.consume, self.spawn, **options)

    def test_readdress_generation_mismatch_never_consumes_or_pauses(self):
        pending = self.run_window(prepared_connection=['d' * 32, list(self.connection[1]), list(self.port)])
        self.assertIn('Prepared USB connection changed', pending['reason'])
        self.consume.assert_not_called()
        self.control.assert_not_called()
        self.spawn.assert_not_called()

    def test_readdress_same_generation_can_enter_the_normal_window(self):
        self.assertTrue(self.run_window(prepared_connection=self.connection)['services_restored'])

    def assert_paused(self):
        self.assertTrue(all(row['ActiveState'] == 'inactive' for row in self.units.values()))
        self.assertFalse(any(call.args[0] == 'start' for call in self.control.call_args_list))

    def test_verified_child_restores_original_units(self):
        result = self.run_window()
        self.assertEqual(result['result'], 'strip-window-finished')
        self.assertEqual({name for name, row in self.units.items() if row['ActiveState'] == 'active'}, self.original)
        self.wait.assert_called_once_with(self.child)
        self.spawn.assert_called_once_with(self.connection, *self.files.values())
        self.assertEqual(self.verify.call_args.args[1:4], (b'child output', b'', 0))

    def test_failed_evidence_keeps_services_paused(self):
        self.verify.side_effect = ValueError('unknown child')
        self.assertFalse(self.run_window()['services_restored'])
        self.assertEqual(self.journal.log.call_args.kwargs['pending_lease'], 'scan')
        self.assertEqual(self.journal.log.call_args.kwargs['lease_identity'], [50, 7])
        wait = next(call.kwargs['monotonic_usec'] for call in self.journal.log.call_args_list
                    if call.args[0] == 'child-wait-return')
        self.assertGreaterEqual(self.journal.log.call_args.kwargs['monotonic_usec'], wait)
        self.assert_paused()

    def test_verified_noop_still_needs_clean_lease(self):
        self.verify.return_value = {'classification': 'no-operation'}
        self.lease.clear.side_effect = [nullcontext(), nullcontext(), ValueError('dirty')]
        self.assertFalse(self.run_window()['services_restored'])
        self.assert_paused()

    def test_verified_child_cannot_restore_changed_interface(self):
        self.holders.side_effect = [self.census, dict(self.census, scan_interface_identity=((), None))]
        self.assertFalse(self.run_window()['services_restored'])
        self.assert_paused()

    def test_verified_child_cannot_restore_if_independent_service_changed(self):
        self.independent.side_effect = [{}, {}, {}, ValueError('active independent service')]
        self.assertFalse(self.run_window()['services_restored'])
        self.assert_paused()

    def test_dirty_preflight_never_consumes_or_stops(self):
        self.lease.clear.side_effect = ValueError('dirty')
        self.assertFalse(self.run_window()['services_restored'])
        self.consume.assert_not_called()
        self.control.assert_not_called()
        self.spawn.assert_not_called()

    def test_pre_spawn_failure_can_restore_original_services(self):
        self.journal.create.side_effect = OSError('receipt paths unavailable')
        self.assertTrue(self.run_window()['services_restored'])
        self.spawn.assert_not_called()

    def test_failed_spawn_call_does_not_authorize_restore(self):
        self.spawn.side_effect = OSError('unknown launch completion')
        self.assertFalse(self.run_window()['services_restored'])
        self.assert_paused()


class SealedLauncherTests(unittest.TestCase):
    @unittest.skipUnless(os.geteuid() == 0 and Path('/usr/bin/python3.11').is_file(),
                         'Requires the root Linux test container')
    def test_actual_ordinary_python_imports_the_sealed_inventory(self):
        import pwd
        from tools import scan_strip_launcher as launcher

        account = pwd.getpwuid(1000)
        checkout = Path(__file__).resolve().parent
        files = {name: (checkout / name).read_bytes() for name in launcher.package.SOURCES}
        files.update({'template.bin': b'fixture', launcher.package.LIBRARY: b'unused'})
        args = ['--template', '/user/template.bin', '--library', '/user/library.so', '--help']
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            with patch.object(launcher, 'RUNTIME', Path(tmp)), patch.object(launcher.pwd, 'getpwnam', return_value=account):
                # The controlled parent is traversable to the ordinary child,
                # while the child has no write access to its source tree.
                os.chmod(tmp, 0o755)
                with launcher.stage(files, args) as launch:
                    staged, = Path(tmp).iterdir()
                    self.assertEqual((staged / 'tools/scan_strip_once.py').stat().st_mode & 0o777, 0o444)
                    child = launch(('a' * 32, (1, 2, 3), (4, 5)), out.fileno(), err.fileno())
                    self.assertEqual(child.wait(), 0, os.pread(err.fileno(), 65536, 0))
                    self.assertIn(b'--device-lock', os.pread(out.fileno(), 65536, 0))
                    with self.assertRaises(ValueError):
                        launch(('a' * 32, (1, 2, 3), (4, 5)), out.fileno(), err.fileno())
                self.assertFalse(staged.exists())

    @unittest.skipUnless(os.geteuid() == 0, 'Requires the root Linux test container')
    def test_actual_lease_rejects_dirty_content_and_replaced_inode(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            path = Path(directory) / 'usb.lease'
            path.touch(mode=0o660)
            path.chmod(0o660)
            lease = root.LeasePin(stack, path)
            with lease.clear():
                self.assertEqual(lease.pending(), 'empty')
            path.write_bytes(b'scan-settings\n')
            self.assertEqual(lease.pending(), 'scan-settings')
            with self.assertRaisesRegex(ValueError, 'reconciliation'), lease.clear():
                self.fail('Dirty lease borrowed')
            path.rename(path.with_suffix('.saved'))
            path.touch(mode=0o660)
            path.chmod(0o660)
            with self.assertRaisesRegex(ValueError, 'inode'), lease.clear():
                self.fail('Replacement lease borrowed')
