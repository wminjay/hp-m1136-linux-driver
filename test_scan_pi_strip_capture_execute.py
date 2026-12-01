import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools import scan_pi_strip_capture_execute as entry
from tools import scan_strip_package as package
from tools.scan_strip_provision import ANCHOR, LEAVES


class SealedEntryTests(unittest.TestCase):
    def setUp(self):
        self.ready = dict(directory=str(package.PACKAGE_PARENT / 'scan-strip-package-20261130-002211-bbec32'),
                          plan=dict(output_name='scan-strip-run-20261130-002211-bbec32'),
                          package_sha256='d' * 64)
        self.real_payload = entry.root_payload()

    def subprocess(self, program, raw):
        return subprocess.run([sys.executable, '-I', '-S', '-B', '-c', program], input=raw,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd='/')

    def test_isolated_root_review_imports_the_real_inventory_from_bytes(self):
        rows = json.loads(self.real_payload)
        for row in rows:
            if row[0] == 'tools.scan_strip_root':
                actual = base64.b64decode(row[1])
                fixture = b'\ndef require_root_runtime():\n    raise SystemExit(79)\n'
                row[1] = base64.b64encode(actual + fixture).decode('ascii')
                break
        payload = package.encoded(rows)
        returned = self.subprocess(entry.root_program(self.ready, payload, None), payload)
        self.assertEqual((returned.returncode, returned.stdout, returned.stderr), (79, b'', b''))

    def test_reconnect_branch_uses_only_the_independent_receipt_pins(self):
        rows = json.loads(self.real_payload)
        for row in rows:
            if row[0] == 'tools.scan_strip_root':
                row[1] = base64.b64encode(base64.b64decode(row[1]) + b'\ndef require_root_runtime():\n    pass\n').decode('ascii')
            elif row[0] == 'tools.scan_strip_recovery':
                fixture = b'def check(p, c):\n    return dict(package_sha256=p, child_sha256=c, restoration_authorized=False)\n'
                row[1] = base64.b64encode(fixture).decode('ascii')
        payload = package.encoded(rows)
        child_pin = 'e' * 64
        program = entry.pinned_program(payload, PACKAGE_PIN=self.ready['package_sha256'], CHILD_PIN=child_pin, DIRECTORY=None)
        returned = self.subprocess(program, payload)
        self.assertEqual((returned.returncode, returned.stderr), (0, b''))
        self.assertEqual(json.loads(returned.stdout)['result'], dict(package_sha256=self.ready['package_sha256'],
                         child_sha256=child_pin, restoration_authorized=False))

    def test_restore_route_keeps_a_stopped_result_nonzero(self):
        rows = json.loads(self.real_payload)
        for row in rows:
            if row[0] == 'tools.scan_strip_restore':
                fixture = b'def run(d, p, c):\n    return dict(directory=d, package_sha256=p, child_sha256=c, result="strip-reconnect-stopped", lease_cleared=None, services_restored=False)\n'
                row[1] = base64.b64encode(fixture).decode('ascii')
        payload = package.encoded(rows)
        child_pin = 'e' * 64
        program = entry.root_program(self.ready, payload, None, child_pin=child_pin)
        returned = self.subprocess(program, payload)
        self.assertEqual((returned.returncode, returned.stderr), (2, b''))
        result = json.loads(returned.stdout)['result']
        self.assertEqual((result['directory'], result['package_sha256'], result['child_sha256']),
                         (self.ready['directory'], self.ready['package_sha256'], child_pin))
        self.assertIsNone(result['lease_cleared'])
        self.assertIs(result['services_restored'], False)

    def test_modified_or_extra_payload_bytes_are_rejected(self):
        program = entry.root_program(self.ready, self.real_payload, None)
        for raw in (self.real_payload[:-1] + b' ', self.real_payload + b'x'):
            with self.subTest(size=len(raw)):
                returned = self.subprocess(program, raw)
                self.assertEqual(returned.stdout, b'')
                self.assertNotEqual(returned.returncode, 0)
                self.assertIn(b'Pinned root source payload', returned.stderr)

    def test_complete_fixture_receipt_requires_all_waits_and_both_pins(self):
        result = dict(result='strip-package-verified', package_sha256=self.ready['package_sha256'],
                      plan=self.ready['plan'], root_state=dict(anchor=str(ANCHOR), ready=False,
                      directories=dict.fromkeys(LEAVES, 'missing')))
        report = dict(root_payload_sha256=package.digest(self.real_payload),
                      package_sha256=self.ready['package_sha256'], result=result)
        row = dict(stage='strip-root-returned', root_wait=0, root_stdout=package.encoded(report).decode('ascii'),
                   root_stderr='')
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / 'ssh.stderr').touch()

            def save():
                raw = package.encoded(row)
                (work / 'ssh.stdout').write_bytes(raw)
                (work / 'ssh-result.json').write_bytes(package.encoded(
                    dict(ssh_wait=0, **{'ssh.stdout': dict(bytes=len(raw), sha256=package.digest(raw))})))

            save()
            self.assertEqual(entry.verify_result(work, 0, self.ready, self.real_payload, None), result)
            with self.assertRaisesRegex(ValueError, 'Verified root review result'):
                entry.verify_result(work, 0, self.ready, self.real_payload, None, provision_state=True)
            row['root_wait'] = 2
            save()
            with self.assertRaisesRegex(ValueError, 'sealed root result'):
                entry.verify_result(work, 0, self.ready, self.real_payload, None)
            row['root_wait'] = 0
            report['root_payload_sha256'] = 'a' * 64
            row['root_stdout'] = package.encoded(report).decode('ascii')
            save()
            with self.assertRaisesRegex(ValueError, 'root result pins'):
                entry.verify_result(work, 0, self.ready, self.real_payload, None)
