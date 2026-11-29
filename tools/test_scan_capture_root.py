"""Model service transitions around the scan child launch boundary."""
from contextlib import ExitStack
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import scan_capture_root as capture


class ScanWindowTests(unittest.TestCase):
    def exercise(self, fail):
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

        def holders(scope):
            if fail == 'holder census':
                raise transient
            return {}

        prepared = {'plan': dict(address=6, output_name='scan-capture-run-20261129-074609-9cf38a',
                                 library_sha256='0'*64,
                                 capture=dict(mode='RGB8', rect=[0, 0, 1169, 826], template_sha256='1'*64,
                                              expected_width=None, expected_rows=None))}
        with TemporaryDirectory() as directory, ExitStack() as stack:
            facade = SimpleNamespace(**{name: getattr(os, name) for name in
                ('O_RDONLY', 'O_RDWR', 'O_WRONLY', 'O_DIRECTORY', 'O_NOFOLLOW', 'O_CLOEXEC',
                 'O_CREAT', 'O_EXCL', 'open', 'close', 'mkdir', 'fsync', 'write')})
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
            launch = stack.enter_context(patch.object(capture.subprocess, 'Popen', side_effect=transient))
            result = capture.run(directory, 'a'*64, 'non-sensitive')
            events = [json.loads(line) for line in
                      (Path(directory)/'root-control'/'events.jsonl').read_text().splitlines()]
        return result, actions, events, launch.call_count

    def test_pre_spawn_holder_failure_restores_only_previously_active_units(self):
        result, actions, events, launches = self.exercise('holder census')
        self.assertTrue(result['services_restored'])
        self.assertEqual(result['reason'], 'holder census')
        self.assertEqual(launches, 0)
        self.assertEqual([unit for verb, unit in actions if verb == 'start'],
                         ['airsaned.service', 'cups.service', 'cups.socket'])
        self.assertEqual(events[-2]['event'], 'pre-spawn-services-restored')

    def test_failed_stop_restores_the_one_service_it_stopped(self):
        result, actions, _, launches = self.exercise('stop')
        self.assertTrue(result['services_restored'])
        self.assertEqual(actions, [('stop', 'cups.socket'), ('start', 'cups.socket')])
        self.assertEqual(launches, 0)

    def test_launch_error_does_not_restore_without_a_child_receipt(self):
        result, actions, _, launches = self.exercise('spawn')
        self.assertFalse(result['services_restored'])
        self.assertFalse(any(verb == 'start' for verb, _ in actions))
        self.assertEqual(launches, 1)


if __name__ == '__main__':
    unittest.main()
