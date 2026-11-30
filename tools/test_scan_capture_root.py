"""Model service transitions around the scan child launch boundary."""
from contextlib import ExitStack
from copy import deepcopy
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import scan_capture_root as capture
from tools import scan_pi_capture_execute as execute
from driver_reimplementation.scanner_capture_profile import CAPTURE_1200,CONFIGURE_1200_RECT


class ScanWindowTests(unittest.TestCase):
    def exercise(self, fail, dpi=150, *, gray1200=False, post_idle=False):
        transient = RuntimeError(fail)
        rows = {unit: dict(ActiveState='active', InvocationID=unit, LoadState='loaded',
                           UnitFileState='enabled', Triggers='', TriggeredBy='')
                for unit in capture.window.UNITS}
        rows['cups.path']['ActiveState'] = 'inactive'
        actions = []

        def control(verb, unit):
            actions.append((verb, unit))
            row = rows[unit]
            row['ActiveState'] = 'active' if verb == 'start' else 'inactive'
            if verb == 'start':
                row['InvocationID'] = 'new ' + unit
            if verb == 'stop' and fail == 'stop':
                raise transient
            return dict(returncode=0, stdout_bytes=0, stderr_bytes=0)

        def fstat(fd):
            return SimpleNamespace(st_uid=0, st_gid=0, st_mode=os.fstat(fd).st_mode)

        def holders(scope, *, scanner):
            self.assertEqual(scope, {'device': {'address': 6}})
            self.assertIs(scanner, True)
            if fail == 'holder census':
                raise transient
            return {'node_identity': (1, 2, 3, 4), 'scan_port_identity': (1, 7),
                    'scan_interface_identity': (8, 9, 10)}

        prepared = {'plan': dict(address=6, output_name='scan-capture-run-20261129-074609-9cf38a',
                                 library_sha256='0'*64,
                                 capture=dict(mode='RGB8', resolution_dpi=dpi, rect=[0, 0, 100, 100], template_sha256='1'*64,
                                              expected_width=None, expected_rows=None))}
        with TemporaryDirectory() as directory, ExitStack() as stack:
            parent=Path(directory)
            path=parent/'capture';path.mkdir()
            qualified=parent/'scan-config-package-20261130-074609-9cf38a'
            if gray1200:
                control_root=qualified/'root-control';control_root.mkdir(mode=0o700,parents=True)
                (control_root/capture.package.QUALIFICATION_FILE).write_text('ordinary fixture receipt')
                prepared['plan']['qualified_by']=qualified.name
                prepared['plan']['capture'].update(mode='Gray8',profile=CAPTURE_1200,rect=list(CONFIGURE_1200_RECT))
            facade = SimpleNamespace(**{name: getattr(os, name) for name in
                ('O_RDONLY', 'O_RDWR', 'O_WRONLY', 'O_DIRECTORY', 'O_NOFOLLOW', 'O_CLOEXEC', 'O_NONBLOCK',
                 'O_CREAT', 'O_EXCL', 'open', 'close', 'mkdir', 'fsync', 'pread', 'write')})
            facade.uname = lambda: SimpleNamespace(nodename='printpi', machine='armv6l')
            facade.getuid = facade.geteuid = lambda: 0
            facade.getcwd = lambda: '/'
            facade.fstat = fstat
            facade.getgrouplist = lambda *_: [1000]
            stack.enter_context(patch.object(capture, 'os', facade))
            stack.enter_context(patch.object(capture, 'struct', SimpleNamespace(calcsize=lambda _: 4)))
            stack.enter_context(patch.object(capture, 'sys', SimpleNamespace(
                flags=SimpleNamespace(isolated=True, no_site=True), dont_write_bytecode=True)))
            stack.enter_context(patch.object(capture.package, 'verify', return_value=prepared))
            stack.enter_context(patch.object(capture.window, 'snapshot', side_effect=lambda: deepcopy(rows)))
            stack.enter_context(patch.object(capture.window, 'control', side_effect=control))
            stack.enter_context(patch.object(capture.live, 'survey', return_value={
                'queue_coverage':'pinned-cups-2.4.2-valid-active-job-list'}))
            stack.enter_context(patch.object(capture.issue, 'device_holders', side_effect=holders))
            stack.enter_context(patch.object(capture, 'current_boot_id', return_value='b'*32))
            if post_idle:
                observation='/var/tmp/m1136-natural-idle.Abc123'
                prepared['plan']['idle_observation']=observation
                prepared['plan']['capture']['mode']='Gray8'
                checks=[]
                def observe(path,address):
                    self.assertEqual((path,address),(Path(observation),6))
                    checks.append([row['ActiveState'] for row in rows.values()])
                    self.assertEqual(all(state=='inactive' for state in checks[-1]),len(checks)>1)
                    if fail=='idle not completed' or (fail=='idle changed' and len(checks)==2):
                        raise transient
                    return dict(comparison={'usb_address':6,'urb_count':86})
                stack.enter_context(patch.object(capture,'post_idle_receipt',side_effect=observe))
            if gray1200:
                stack.enter_context(patch.object(capture.package,'usb_node_identity',return_value=(1,2,3,4)))
                def validate(fd,boot,address,node,library,plan):
                    self.assertEqual((boot,address,node,plan['profile']),('b'*32,6,(1,2,3,4),CAPTURE_1200))
                    self.assertEqual(os.pread(fd,1024,0),b'ordinary fixture receipt')
                    if fail=='stale receipt':raise transient
                qualification=stack.enter_context(patch.object(capture.package,'require_qualification',side_effect=validate))
            missing_receipt = fail == 'missing child receipt'
            child = SimpleNamespace(returncode=0, wait=lambda: 0)
            launch = stack.enter_context(patch.object(capture.subprocess, 'Popen',
                side_effect=None if missing_receipt else transient, return_value=child))
            if fail in ('stale receipt','idle not completed'):
                with self.assertRaisesRegex(RuntimeError,fail):
                    capture.run(path, 'a'*64, 'non-sensitive')
                self.assertFalse(actions or launch.called or (path/'root-control').exists())
                return
            result = capture.run(path, 'a'*64, 'non-sensitive')
            if post_idle:
                self.assertEqual(len(checks),2)
            if missing_receipt:
                original_actions = list(actions)
                with self.assertRaises(FileExistsError):
                    capture.run(path, 'a'*64, 'non-sensitive')
                launch.assert_called_once()
                self.assertEqual(actions, original_actions)
            if gray1200:
                self.assertEqual(qualification.call_count,2)
                self.assertEqual(launch.call_args.kwargs['pass_fds'],(qualification.call_args.args[0],))
                self.assertTrue((qualified/'root-control'/'scan-1200-capture-consumed').is_dir())
            events = [json.loads(line) for line in
                      (path/'root-control'/'events.jsonl').read_text().splitlines()]
            argv = launch.call_args.args[0] if launch.called else ()
        return result, actions, events, argv

    def test_pre_spawn_holder_failure_restores_only_previously_active_units(self):
        result, actions, events, launches = self.exercise('holder census')
        self.assertTrue(result['services_restored'])
        self.assertEqual(result['reason'], 'holder census')
        self.assertFalse(launches)
        self.assertEqual([unit for verb, unit in actions if verb == 'start'],
                         ['airsaned.service', 'cups.service', 'cups.socket'])
        self.assertEqual(events[-2]['event'], 'pre-spawn-services-restored')

    def test_failed_stop_restores_the_one_service_it_stopped(self):
        result, actions, _, launches = self.exercise('stop')
        self.assertTrue(result['services_restored'])
        self.assertEqual(actions, [('stop', 'cups.socket'), ('start', 'cups.socket')])
        self.assertFalse(launches)

    def test_launch_error_does_not_restore_without_a_child_receipt(self):
        result, actions, events, argv = self.exercise('spawn')
        self.assertFalse(result['services_restored'])
        self.assertFalse(any(verb == 'start' for verb, _ in actions))
        self.assertNotIn("'--dpi'", argv[-1])
        self.assertEqual(next(event for event in events if event['event'] == 'child-spawn-intent')['boot_id'], 'b'*32)
        for dpi in (75, 300, 600):
            _,_,_,argv = self.exercise('spawn',dpi=dpi)
            self.assertIn(f"'--dpi', '{dpi}'", argv[-1])

    def test_zero_child_exit_without_a_receipt_keeps_pause_and_consumes_package(self):
        result, actions, events, _ = self.exercise('missing child receipt', post_idle=True)
        self.assertEqual(capture.exit_status(result), 2)
        self.assertTrue(result['child_spawned'])
        self.assertEqual(result['child_wait'], 0)
        self.assertEqual(result['error'], 'JSONDecodeError')
        self.assertFalse(result['services_restored'])
        self.assertFalse(any(verb == 'start' for verb, _ in actions))
        self.assertEqual(events[-2]['event'], 'child-wait-return')
        self.assertEqual(events[-1]['event'], 'window-stopped')

    def test_1200_start_requires_live_receipt_before_any_service_changes(self):
        self.exercise('stale receipt',dpi=1200,gray1200=True)
        _,_,events,argv=self.exercise('spawn',dpi=1200,gray1200=True)
        event=next(e for e in events if e['event']=='configuration-qualified')
        self.assertEqual(event['boot_id'],'b'*32)
        self.assertIn("'--qualification-fd'",argv[-1])

    def test_post_idle_receipt_is_checked_before_consumption_and_again_when_paused(self):
        self.exercise('idle not completed',post_idle=True)
        result, actions, events, launches=self.exercise('idle changed',post_idle=True)
        self.assertTrue(result['services_restored'])
        self.assertFalse(launches)
        self.assertTrue(any(verb=='start' for verb,_ in actions))
        self.assertFalse(any(event['event']=='post-idle-confirmed' for event in events))
        result, _, events, launches=self.exercise('spawn',post_idle=True)
        self.assertTrue(launches)
        self.assertEqual(result['post_idle']['comparison']['urb_count'],86)
        intent=next(i for i,event in enumerate(events) if event['event']=='child-spawn-intent')
        self.assertEqual(events[intent-1]['event'],'post-idle-confirmed')

    def test_sealed_wrapper_preserves_the_verified_capture_result(self):
        cases = (
            ('known-scan-normal', 0, True, 'scan-window-finished', 0),
            ('known-scan-normal', 0, False, 'scan-window-finished', 2),
            ('known-scan-normal', 0, True, 'scan-window-not-completed', 2),
            ('known-scan-cancelled', 130, True, 'scan-window-finished', 130),
            ('known-scan-rejected', 2, True, 'scan-window-finished', 2),
            ('known-settings-changed-before-lock', 2, True, 'scan-window-finished', 2),
        )
        for classification, child, restored, disposition, expected in cases:
            with self.subTest(classification=classification,restored=restored,disposition=disposition):
                receipt=dict(result=disposition,services_restored=restored,child_wait=child,
                             verification=dict(classification=classification))
                roots=dict.fromkeys(execute.ROOT_MODULES,'')
                roots['tools.scan_capture_root']=(inspect.getsource(capture.exit_status)
                                                +f'\ndef run(*args): return {receipt!r}\n').encode().hex()
                bootstrap=('import sys,json,types\n'
                           'for p in ("driver_reimplementation","tools"):\n'
                           ' sys.modules[p]=types.ModuleType(p)\n'
                           'sys.stdout.buffer.write(b"")')
                ready=dict(directory='/nonexistent-test',package_sha256='a'*64)
                with patch.object(execute,'review_prepared',return_value=(ready,b'',roots)), \
                        patch.object(execute.client,'bootstrap',return_value=bootstrap):
                    _,_,program=execute.prepare_execution(Path('.'),'empty')
                passed=subprocess.run([sys.executable,'-I','-B','-c',program],capture_output=True,timeout=15)
                self.assertEqual(passed.stderr,b'')
                self.assertEqual(passed.returncode,expected)
                self.assertEqual(json.loads(passed.stdout),receipt)


if __name__ == '__main__':
    unittest.main()
