"""Modeled ordinary staging and read-only package evidence."""
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

from test_scan_capture_gray1200_strip import TEMPLATE
from tools import scan_pi_strip_capture_prepare as host, scan_strip_package as package, scan_strip_prepare_remote as staging


STAMP = '20261130-224632-48650a'
GRAY, RGB = tuple(package.PROFILES)


class StripPackage(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.parent = Path(root.name).resolve()
        for name, value in (('PACKAGE_PARENT', self.parent), ('PACKAGE_IDS', (os.geteuid(), os.getegid()))):
            mocked = patch.object(package, name, value)
            mocked.start()
            self.addCleanup(mocked.stop)
        self.run_name = 'scan-strip-package-' + STAMP
        self.native = self.parent / ('scan-settings-' + STAMP)
        self.native.mkdir(mode=0o700)
        self.library = b'synthetic fixture bytes, never loaded'
        path = self.native / package.LIBRARY
        path.write_bytes(self.library)
        path.chmod(0o500)
        self.files = {name: (host.ROOT / name).read_bytes() for name in package.SOURCES}
        self.files['template.bin'] = TEMPLATE
        self.models = {name: (host.ROOT / name).read_bytes() for name in host.MODEL_SOURCES}

    def plan(self, profile=GRAY):
        return dict(address=17, output_name='scan-strip-run-' + STAMP,
                    library_sha256=package.digest(self.library), library_bytes=len(self.library),
                    **package.plans(TEMPLATE, profile))

    def stage(self, model_test=None, *, profile=GRAY):
        inspect = Mock()
        if model_test is None:
            def model_test(path, suite):
                self.assertTrue((path / 'tools' / 'scan_strip_once.py').is_file())
                self.assertFalse((path / package.LIBRARY).exists())
                self.assertEqual(suite, host.MODEL_SUITE)
                return dict(tests=suite[1], success=True, skips=0)
        ready = staging.prepare(self.parent, self.run_name, self.files, self.models, str(self.native),
                                self.plan(profile), host.MODEL_SUITE, read_only_identity=inspect, model_test=model_test)
        self.assertEqual(inspect.call_args_list, [call(17), call(17)])
        return ready

    def test_exact_paired_plans_reject_mutations_and_square_profiles(self):
        for profile in (GRAY, RGB):
            with self.subTest(profile=profile):
                plan = self.plan(profile)
                candidate = package.PROFILES[profile]
                self.assertIs(package.validate_plan(plan), candidate)
                self.assertEqual(plan['qualification'], dict(plan['capture'], profile=candidate.configuration))
                self.assertEqual(plan['capture']['settings_sha256'], candidate.set_sha256)
                for stage, field, changed in (('qualification', 'profile', candidate.capture),
                                              ('qualification', 'rect', [0, 0, 1169, 850]),
                                              ('capture', 'resolution_dpi', 1200.0),
                                              ('capture', 'automatic_retry', 0),
                                              ('capture', 'expected_width', 1200)):
                    bad = deepcopy(plan)
                    bad[stage][field] = changed
                    with self.assertRaises(ValueError):
                        package.describe(self.files, bad)
        with self.assertRaisesRegex(ValueError, 'retained GET6'):
            package.plans(TEMPLATE[:-1] + b'\x00', GRAY)
        with self.assertRaisesRegex(ValueError, 'explicit strip'):
            package.plans(TEMPLATE, 'gray-1200-roi-service-v1')

    def test_staged_tree_matches_manifest_and_child_arguments(self):
        ready = self.stage(profile=RGB)
        directory = self.parent / self.run_name
        raw = package.manifest({**self.files, package.LIBRARY: self.library}, self.plan(RGB))
        pin = package.digest(raw)
        self.assertEqual(ready['package_sha256'], pin)
        manifest, files = package.read_verified(directory, pin)
        self.assertEqual(files, {**self.files, package.LIBRARY: self.library})
        self.assertEqual(manifest, json.loads(raw))
        self.assertEqual(package.child_arguments(directory, manifest['plan']),
                         ['--template', str(directory / 'template.bin'), '--template-sha256', package.TEMPLATE_PIN,
                          '--library', str(directory / package.LIBRARY), '--library-sha256', package.digest(self.library),
                          '--address', '17', '--device-lock', package.DEVICE_LOCK,
                          '--output', str(self.parent / self.plan()['output_name']), '--profile', RGB])
        self.assertFalse((self.parent / self.plan()['output_name']).exists())
        self.assertEqual(ready['root_invocations'], 0)
        self.assertFalse(any(ready[k] for k in ('services_modified', 'usb_opened', 'scan_started',
                                                'native_library_loaded', 'execution_consumed')))

    def test_tampered_tree_and_wrong_pin_are_rejected(self):
        ready = self.stage()
        directory = Path(ready['directory'])
        pin = ready['package_sha256']
        with self.assertRaisesRegex(ValueError, 'independently pinned'):
            package.verify(directory, '1' * 64)
        extra = directory / 'tools' / 'extra.py'
        extra.touch()
        with self.assertRaisesRegex(ValueError, 'unexpected strip package source'):
            package.verify(directory, pin)
        extra.unlink()
        leaf = directory / 'tools' / 'scan_strip_once.py'
        leaf.unlink()
        leaf.symlink_to(self.native / package.LIBRARY)
        with self.assertRaises(OSError):
            package.verify(directory, pin)

    def test_wrong_native_and_failed_models_do_not_publish(self):
        inspect, tests = Mock(), Mock()
        library = self.native / package.LIBRARY
        library.chmod(0o400)
        with self.assertRaisesRegex(ValueError, 'fixed private file metadata'):
            staging.prepare(self.parent, self.run_name, self.files, self.models, str(self.native),
                            self.plan(), host.MODEL_SUITE, read_only_identity=inspect, model_test=tests)
        inspect.assert_not_called()
        tests.assert_not_called()
        library.chmod(0o500)
        with self.assertRaisesRegex(ValueError, 'exact isolated strip model'):
            self.stage(model_test=Mock(return_value=dict(tests=1, success=True, skips=0)))
        self.assertFalse((self.parent / self.run_name).exists())

    def test_local_review_rejects_altered_remote_pin_and_source(self):
        ready = self.stage()
        native = dict(directory=str(self.native), library_sha256=package.digest(self.library),
                      library_bytes=len(self.library))
        local = self.parent / host.PREPARATION / STAMP
        local.mkdir(parents=True)
        preparer = (host.ROOT / host.REMOTE).read_bytes()

        def write(name, raw):
            path = local / name
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.write_bytes(raw)

        def owned_result(row):
            raw = package.encoded(row)
            write('ssh.stdout', raw)
            write('ssh.stderr', b'')
            write('ssh-result.json', package.encoded(dict(ssh_wait=0,
                  **{'ssh.stdout': dict(bytes=len(raw), sha256=package.digest(raw))})))

        for name, data in self.files.items():
            write('package/' + name, data)
        write('source-pins.json', package.encoded({name: package.digest(data) for name, data in
              {**self.files, **self.models, host.REMOTE: preparer}.items()}))
        write('plan.json', package.encoded(self.plan()))
        write('native-build-reference.json', package.encoded(dict(evidence='native-evidence', **native)))
        write('remote.py', host._program(self.run_name, self.files, self.models, native, self.plan(), preparer))
        with (patch.object(host, 'ROOT', self.parent),
              patch.object(host, 'review_native', return_value=native),
              patch.object(host, '_source_snapshot', return_value=(self.files, self.models))):
            target = self.parent / host.REMOTE
            target.parent.mkdir()
            target.write_bytes(preparer)
            owned_result(ready)
            self.assertEqual(host.review_prepared(local), ready)
            owned_result(dict(ready, package_sha256='1' * 64))
            with self.assertRaisesRegex(ValueError, 'independent ordinary'):
                host.review_prepared(local)
            owned_result(ready)
            write('package/tools/scan_strip_once.py', b'changed')
            with self.assertRaisesRegex(ValueError, 'sources changed'):
                host.review_prepared(local)
