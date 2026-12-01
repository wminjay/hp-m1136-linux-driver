from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_scan_capture_gray1200_strip import TEMPLATE
from tools import scan_pi_strip_capture_execute as execute
from tools import scan_pi_strip_readdress as host
from tools import scan_strip_package as package
from tools import scan_strip_registry as registry
from tools import scan_strip_root as root


OLD = '20261201-004220-a8a9a4'
NEW = '20261201-040305-8d32a9'


class ReaddressEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.files = {name: (host.ROOT / name).read_bytes() for name in package.SOURCES}
        self.files['template.bin'] = TEMPLATE
        profile = 'rgb-1200-bottom-strip-capture-v1'
        plan = dict(address=5, output_name='scan-strip-run-' + OLD, library_sha256='c' * 64, library_bytes=12560,
                    **package.plans(self.files['template.bin'], profile))
        self.previous = dict(directory=str(package.PACKAGE_PARENT / ('scan-strip-package-' + OLD)), plan=plan,
                             package_sha256=package.digest(package.describe(self.files, plan)))
        self.plan = host.plan_for(self.previous, 6, NEW)
        self.receipt = dict(stage='strip-capture-readdressed', plan=self.plan,
                            directory=str(package.PACKAGE_PARENT / ('scan-strip-package-' + NEW)),
                            package_sha256=package.digest(package.describe(self.files, self.plan)),
                            previous_package_sha256=self.previous['package_sha256'],
                            connection=['d' * 32, [1, 2, (189 << 8) | 5], [3, 4]],
                            model_tests_run=0, root_invocations=0, services_modified=False, native_library_loaded=False,
                            usb_opened=False, scan_started=False, execution_consumed=False)

    def test_only_valid_different_address_can_be_resealed(self):
        self.assertEqual(self.plan, dict(self.previous['plan'], address=6, output_name='scan-strip-run-' + NEW))
        for invalid in (5, False, 0, 128):
            with self.assertRaisesRegex(ValueError, 'different Pi USB address'):
                host.plan_for(self.previous, invalid, NEW)
        with self.assertRaisesRegex(ValueError, 'New package stamp'):
            host.plan_for(self.previous, 6, OLD)

    def test_package_receipt_and_generation_are_independently_checked(self):
        self.assertEqual(host.verify_result(self.receipt, self.previous, self.plan, self.files), self.receipt)
        for altered in (dict(self.receipt, model_tests_run=22), dict(self.receipt, previous_package_sha256='1' * 64),
                        dict(self.receipt, package_sha256='2' * 64)):
            with self.assertRaisesRegex(ValueError, 'readdressing receipt'):
                host.verify_result(altered, self.previous, self.plan, self.files)
        wrong_node = dict(self.receipt, connection=['e' * 32, [1, 2, (189 << 8) | 4], [3, 4]])
        with self.assertRaisesRegex(ValueError, 'node does not match'):
            host.verify_result(wrong_node, self.previous, self.plan, self.files)

    def test_review_uses_owned_transport_and_exact_predecessor(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory).resolve()
            original = repo / 'original' / OLD
            original.mkdir(parents=True)
            work = repo / host.PREPARATION / NEW
            work.mkdir(parents=True)
            source = repo / host.REMOTE
            source.parent.mkdir()
            source.write_bytes(b'# trusted remote fixture\n')
            program = host.build_program(self.previous, self.plan, self.files, source.read_bytes())
            (work / 'remote.py').write_bytes(program)
            (work / 'previous.json').write_bytes(package.encoded(
                dict(preparation=str(original), package_sha256=self.previous['package_sha256'])))
            (work / 'plan.json').write_bytes(package.encoded(self.plan))
            row = package.encoded(self.receipt)
            (work / 'ssh.stdout').write_bytes(row)
            (work / 'ssh.stderr').touch()
            (work / 'ssh-result.json').write_bytes(package.encoded(dict(ssh_wait=0,
                **{'ssh.stdout': dict(bytes=len(row), sha256=package.digest(row))})))
            with (patch.object(host, 'ROOT', repo), patch.object(host.prepare, 'review_prepared', return_value=self.previous),
                  patch.object(host.prepare, '_source_snapshot', return_value=(self.files, {}))):
                self.assertEqual(host.review_readdressed(work), dict(self.receipt, previous_directory=self.previous['directory']))
                (work / 'remote.py').write_bytes(program + b'# tampered\n')
                with self.assertRaisesRegex(ValueError, 'ordinary readdressing program'):
                    host.review_readdressed(work)

    def test_sealed_program_carries_readdress_lineage_and_connection(self):
        ready = dict(self.receipt, previous_directory=self.previous['directory'])
        program = execute.root_program(ready, execute.root_payload(), 'non-sensitive')
        self.assertIn('PREPARED_CONNECTION=' + repr(self.receipt['connection']), program)
        self.assertIn('PREVIOUS=' + repr((self.previous['directory'], self.previous['package_sha256'])), program)

    def test_shared_predecessor_reservation_blocks_a_second_readdress(self):
        calls = {}

        def consume(pin, name):
            if pin in calls:
                raise registry.PackageConsumed('already reserved')
            calls[pin] = name
            return dict(package_sha256=pin, directory=name)

        previous = (self.previous['directory'], self.previous['package_sha256'])
        with patch.object(registry, 'consume', side_effect=consume):
            result = root.consume_package(self.receipt['directory'], self.receipt['package_sha256'], previous)
            self.assertEqual(result['previous']['package_sha256'], previous[1])
            with self.assertRaises(registry.PackageConsumed):
                root.consume_package(self.receipt['directory'] + '-different', '4' * 64, previous)
            with self.assertRaises(registry.PackageConsumed):
                root.consume_package(*previous, previous=None)
        self.assertNotIn('4' * 64, calls)
