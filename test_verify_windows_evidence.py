import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.verify_windows_evidence import TWAIN_PASS, verify_twain


class TwainEvidenceTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.directory = root / 'export'
        self.directory.mkdir()
        self.manifest_path = root / 'PACKAGE.json'
        self.acceptance = {'result': 'twain-enumeration-and-close-verified',
                           'guest_architecture': 'x64', 'probes': []}
        files = {}
        self.export = {'files': [{'name': 'twain-acceptance.json'}]}
        for arch in ('x86', 'x64'):
            dsm = f'{arch} DSM test fixture'.encode()
            (root / arch).mkdir()
            (root / arch / 'TWAINDSM.dll').write_bytes(dsm)
            probe_hash = hashlib.sha256(f'{arch} probe'.encode()).hexdigest()
            source_hash = hashlib.sha256(f'{arch} source'.encode()).hexdigest()
            files[f'{arch}/m1136-twain-dsm-probe.exe'] = {'sha256': probe_hash}
            files[f'{arch}/m1136_twain_capture_partial.ds'] = {'sha256': source_hash}
            self.acceptance['probes'].append(dict(architecture=arch, exit_code=0, rollback_complete=True,
                                                  probe_sha256=probe_hash, source_sha256=source_hash,
                                                  dsm_sha256=hashlib.sha256(dsm).hexdigest()))
            log = f'twain-{arch}.log'
            (self.directory / log).write_bytes(TWAIN_PASS + b'\r\n')
            self.export['files'].append({'name': log})
        manifest = json.dumps({'schema': 'm1136-bound-twain-dsm-lab-v1', 'files': files}).encode()
        self.manifest_path.write_bytes(manifest)
        self.acceptance['package_manifest_sha256'] = hashlib.sha256(manifest).hexdigest()

    def verify(self):
        (self.directory / 'twain-acceptance.json').write_text(json.dumps(self.acceptance))
        return verify_twain(self.directory, self.export, self.manifest_path)

    def test_confirms_both_architectures_on_x64(self):
        self.assertEqual(self.verify(), {'guest_architecture': 'x64', 'architectures': ['x86', 'x64'],
                                         'rollback_complete': True, 'cap_xfercount': -1})

    def test_rejects_missing_x64_probe_or_log(self):
        x64 = self.acceptance['probes'].pop()
        with self.assertRaisesRegex(ValueError, 'Unexpected TWAIN probe architectures'):
            self.verify()
        self.acceptance['probes'].append(x64)
        self.export['files'].pop()
        with self.assertRaisesRegex(ValueError, 'TWAIN probe log inventory'):
            self.verify()

    def test_rejects_mismatched_executable_and_incomplete_removal(self):
        x64 = self.acceptance['probes'][1]
        for field, replacement in (('probe_sha256', '0' * 64), ('source_sha256', '0' * 64),
                                   ('dsm_sha256', '0' * 64), ('rollback_complete', False)):
            with self.subTest(field=field):
                original = x64[field]
                x64[field] = replacement
                with self.assertRaisesRegex(ValueError, 'TWAIN x64 evidence'):
                    self.verify()
                x64[field] = original
        (self.directory / 'twain-x64.log').write_text('FAIL MSG_CLOSEDSM\n')
        with self.assertRaisesRegex(ValueError, 'TWAIN x64 evidence'):
            self.verify()
