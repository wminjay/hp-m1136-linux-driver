# SPDX-License-Identifier: GPL-2.0-or-later
"""Assembly input, format and publication controls; no device or installation."""
import json
import os
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import assemble_m1136_release as assembly
from tools import audit_m1136_release as release


class ReleaseAssembly(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.inputs = self.root / 'inputs'
        self.inputs.mkdir()
        self.manifest = self.root / 'recipe.json'
        self.output = self.root / 'candidate.tar.gz'
        self.versions = ('2', '4', '1', '3')
        self.files = {name: name.encode('ascii') for name in sorted(release.candidate_inventory(*self.versions))}
        self.recipe = dict(zip(assembly.VERSIONS, self.versions))
        self.recipe.update(epoch=12345, archive_sha256=release.sha(assembly.render(self.files, 12345)), inputs={})
        for index, (name, data) in enumerate(self.files.items()):
            relative = f'staged-{index}'
            (self.inputs / relative).write_bytes(data)
            self.recipe['inputs'][name] = dict(path=relative, sha256=release.sha(data))

    def assemble(self):
        self.manifest.write_text(json.dumps(self.recipe), encoding='ascii')
        return assembly.assemble(self.manifest, self.inputs, self.output)

    def test_deterministic_tar_metadata_inventory_and_checksums(self):
        first = assembly.render(self.files, 12345)
        self.assertEqual(first, assembly.render(dict(reversed(list(self.files.items()))), 12345))
        # This fixture uses literal file contents; actual Debian readback is
        # covered by test_audit_m1136_release and the sealed lab79 replay.
        with patch.object(release, 'audit') as audit:
            self.assertEqual(self.assemble(), self.recipe['archive_sha256'])
            audit.assert_called_once_with(first, self.recipe['archive_sha256'], *self.versions)
        self.assertEqual(self.output.read_bytes(), first)
        with tarfile.open(self.output) as archive:
            entries = archive.getmembers()
            self.assertEqual([entry.name for entry in entries],
                             [f'{release.ROOT}/{name}' for name in sorted([*self.files, 'SHA256SUMS'])])
            for entry in entries:
                self.assertEqual((entry.mode, entry.mtime, entry.uid, entry.gid), (0o644, 12345, 0, 0))
                self.assertTrue(entry.isfile())
        readback = release.strip_root(release.tar_files(first), release.ROOT)
        sums = readback.pop('SHA256SUMS')
        self.assertEqual(readback, self.files)
        release.checksums(sums, readback, release.sha, 64)

    def test_reject_missing_inventory_and_duplicate_manifest_keys(self):
        item = self.recipe['inputs'].pop('README.md')
        with self.assertRaisesRegex(ValueError, 'input inventory'):
            self.assemble()
        self.recipe['inputs']['README.md'] = item
        document = json.dumps(self.recipe)
        self.manifest.write_text('{"epoch": 12345, ' + document[1:], encoding='ascii')
        with self.assertRaisesRegex(ValueError, 'Duplicate manifest key'):
            assembly.assemble(self.manifest, self.inputs, self.output)
        self.assertFalse(self.output.exists())

    def test_reject_changed_input_and_independent_archive_pin(self):
        item = self.recipe['inputs']['README.md']
        path = self.inputs / item['path']
        path.write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError, 'input SHA-256 mismatch: README.md'):
            self.assemble()
        path.write_bytes(self.files['README.md'])
        self.recipe['archive_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'Outer archive SHA-256 mismatch'):
            self.assemble()
        self.assertFalse(self.output.exists())

    def test_reject_path_escape_and_non_regular_objects(self):
        item = self.recipe['inputs']['README.md']
        original = self.inputs / item['path']
        item['path'] = '../outside'
        with self.assertRaisesRegex(ValueError, 'Invalid input path'):
            self.assemble()
        parent = self.inputs / 'external-directory'
        parent.symlink_to(self.root, target_is_directory=True)
        item['path'] = 'external-directory/staged'
        with self.assertRaisesRegex(ValueError, 'escapes root'):
            self.assemble()
        item['path'] = original.name
        original.unlink()
        original.symlink_to(self.manifest)
        with self.assertRaises(OSError):
            self.assemble()
        original.unlink()
        os.mkfifo(original)
        with self.assertRaisesRegex(ValueError, 'Expected a regular file'):
            self.assemble()
        self.assertFalse(self.output.exists())

    def test_readback_failure_and_existing_output_do_not_publish(self):
        with patch.object(release, 'audit', side_effect=ValueError('Invalid package')):
            with self.assertRaisesRegex(ValueError, 'Invalid package'):
                self.assemble()
        self.assertFalse(self.output.exists())
        self.output.write_bytes(b'sealed archive')
        with patch.object(release, 'audit'), self.assertRaises(FileExistsError):
            self.assemble()
        self.assertEqual(self.output.read_bytes(), b'sealed archive')
        self.assertEqual(list(self.root.glob('.m1136-assembly-*')), [])

    def test_per_input_read_limit(self):
        path = self.inputs / 'example'
        path.write_bytes(b'1234')
        self.assertEqual(assembly.read_regular(path, 4), b'1234')
        with self.assertRaisesRegex(ValueError, 'assembly byte budget'):
            assembly.read_regular(path, 3)


if __name__ == '__main__':
    unittest.main()
