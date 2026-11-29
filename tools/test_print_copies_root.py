"""The sealed copy window restores only the known pre-spawn census failure."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tools import print_copies_root as root


class ModelOS:
    def __getattr__(self, name):
        return getattr(os, name)

    @staticmethod
    def fstat(fd):
        return SimpleNamespace(st_uid=0, st_gid=0, st_mode=os.fstat(fd).st_mode)

    getuid = geteuid = staticmethod(lambda: 0)
    getcwd = staticmethod(lambda: '/')
    uname = staticmethod(lambda: SimpleNamespace(nodename='printpi', machine='armv6l'))
    getgrouplist = staticmethod(lambda user, group: [group])


class Recovery(unittest.TestCase):
    def run_window(self, *, census_changes, config_changes=False, after_child=False):
        with tempfile.TemporaryDirectory() as parent, ExitStack() as stack:
            package = Path(parent) / 'package'
            package.mkdir()
            output = 'print-copies-run-20261129-064056-43a4bc'
            plan = dict(address=4, output_name=output, library_sha256='0' * 64, print_test={})
            active = {name: True for name in root.window.UNITS}
            calls = []
            changed = False

            def snapshot():
                return {name: dict(ActiveState='active' if active[name] else 'inactive',
                                   LoadState='loaded', UnitFileState='disabled' if changed else 'enabled',
                                   Triggers='', TriggeredBy='', InvocationID='original') for name in root.window.UNITS}

            def control(action, unit):
                calls.append((action, unit))
                active[unit] = action == 'start'
                return dict(returncode=0, stdout_bytes=0, stderr_bytes=0)

            def census(scope):
                nonlocal changed
                if after_child and spawn.call_count == 0:
                    return {}
                changed = config_changes
                if census_changes:
                    raise root.issue.HolderCensusChanged('holder census changed')
                raise root.issue.IssueFault('USB holder remains')

            child = SimpleNamespace(returncode=0, wait=lambda: 0)
            spawn = Mock(return_value=child)
            patches = (
                patch.object(root, 'os', ModelOS()),
                patch.object(root, 'sys', SimpleNamespace(flags=SimpleNamespace(isolated=True, no_site=True),
                                                         dont_write_bytecode=True)),
                patch.object(root, 'struct', SimpleNamespace(calcsize=lambda name: 4)),
                patch.object(root, 'subprocess', SimpleNamespace(Popen=spawn, DEVNULL=-3)),
                patch.object(root.package, 'verify', return_value={'plan': plan}),
                patch.object(root.live, 'survey', return_value={'queue_coverage': 'pinned-cups-2.4.2-valid-active-job-list'}),
                patch.object(root.window, 'snapshot', side_effect=snapshot),
                patch.object(root.window, 'control', side_effect=control),
                patch.object(root.issue, 'device_holders', side_effect=census),
                patch.object(root.verifier, 'verify', return_value={}),
            )
            for context in patches:
                stack.enter_context(context)
            result = root.run(str(package), '0' * 64)
            events = [json.loads(line)['event'] for line in (package / 'root-control/events.jsonl').read_bytes().splitlines()]
            self.assertFalse((Path(parent) / output).exists())
            self.assertEqual(spawn.call_count, int(after_child))
            self.assertEqual(result['result'], 'print-copies-window-not-completed')
            return result, calls, events

    def test_pre_spawn_roster_change_restores_original_services(self):
        result, calls, events = self.run_window(census_changes=True)
        self.assertTrue(result['services_restored'])
        self.assertEqual([unit for action, unit in calls if action == 'start'], list(root.window.START_ORDER))
        self.assertIn('pre-spawn-services-restored', events)
        self.assertNotIn('child-spawn-intent', events)

    def test_other_census_failures_preserve_paused_state(self):
        result, calls, events = self.run_window(census_changes=False)
        self.assertEqual(result['reason'], 'USB holder remains')
        self.assertFalse(result['services_restored'])
        self.assertNotIn('start-intent', events)

    def test_unit_configuration_change_blocks_restoration(self):
        result, calls, events = self.run_window(census_changes=True, config_changes=True)
        self.assertFalse(result['services_restored'])
        self.assertEqual(result['restoration_error'], 'unit configuration changed')
        self.assertNotIn('start-intent', events)

    def test_post_spawn_roster_change_does_not_use_pre_spawn_recovery(self):
        result, calls, events = self.run_window(census_changes=True, after_child=True)
        self.assertTrue(result['child_spawned'])
        self.assertFalse(result['services_restored'])
        self.assertNotIn('pre-spawn-census-changed', events)


if __name__ == '__main__':
    unittest.main()
