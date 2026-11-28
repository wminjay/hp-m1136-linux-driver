#!/usr/bin/env python3
"""Create a local allowlisted stage-B archive. Never contact Pi or read user scans."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile

from print_pi_build_check import FILES, FIXTURE_SHA, FIXTURE_BYTES, digest, regular, require, verify_bundle

ROOT = Path(__file__).resolve().parents[1]
# Exact post-fix local validation; original pre-Pi evidence remains unchanged.
BASELINE = 'analysis/reimplementation/print-usb/pi-build/20261112-172452-b2e84d/local-fix/full-regression/validation.json'
BASELINE_SHA = 'e060f8774dfc03b2c2f08326341460a3eaee192fbe2ea3fb9e7a0c1f0d310e26'
FIXTURE = 'analysis/reimplementation/print-input/runs/20261109-170518-288152/full-synthetic/offline-only.job'
NEW_FILES = {'tools/print_pi_build_check.py', 'BUILD-ONLY.md'}


def prepare(output):
    require(not output.exists() and not output.is_symlink(), 'New output directory required')
    regular(ROOT/BASELINE)
    require(digest(ROOT/BASELINE) == BASELINE_SHA, 'Prior validation record changed')
    baseline = json.loads((ROOT/BASELINE).read_text())
    paths = {name: ROOT/name for name in FILES}
    paths['fixtures/offline-synthetic.job'] = ROOT/FIXTURE
    paths['BUILD-ONLY.md'] = ROOT/'tools/PRINT-PI-BUILD-ONLY.md'
    # Enumerate exactly these files, never glob the project or scans directory.
    for name, source in paths.items():
        regular(source)
        if name == 'fixtures/offline-synthetic.job':
            require(digest(source) == FIXTURE_SHA and source.stat().st_size == FIXTURE_BYTES, 'Synthetic fixture changed')
        elif name not in NEW_FILES:
            require(digest(source) == baseline['source_hashes'][name], 'Previously validated source changed: '+name)
    os.umask(0o077)
    output.mkdir(mode=0o700)
    bundle = output/'bundle'; bundle.mkdir(mode=0o700)
    manifest = {'schema': 'm1136-print-pi-build-only-v1',
                'created': datetime.datetime.now().astimezone().isoformat(),
                'purpose': 'compile real backend, execute fake-linked tests only',
                'baseline_validation_sha256': BASELINE_SHA,
                'baseline_validation_path': BASELINE,
                'synthetic_fixture_original_path': FIXTURE,
                'files': {}}
    for name, source in sorted(paths.items()):
        target = bundle/name; target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        shutil.copyfile(source, target); target.chmod(0o600)
        require(digest(target) == digest(source), 'Copy mismatch')
        manifest['files'][name] = {'bytes': target.stat().st_size, 'sha256': digest(target)}
    (bundle/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    manifest_sha = digest(bundle/'manifest.json')
    verify_bundle(bundle, manifest_sha)
    archive = output/'print-pi-build-only.tar.gz'
    with tarfile.open(archive, 'x:gz') as tf:
        # No recursive traversal: exactly the verified ordinary files.
        for name in sorted(FILES | {'manifest.json'}):
            source = bundle/name; regular(source)
            entry = tf.gettarinfo(str(source), arcname='bundle/'+name)
            require(entry.isreg(), 'Archive member must be regular')
            entry.uid = entry.gid = 0; entry.uname = entry.gname = ''
            entry.mode = 0o600; entry.mtime = 0
            with source.open('rb') as f:
                tf.addfile(entry, f)
    with tarfile.open(archive, 'r:gz') as tf:
        members = tf.getmembers()
        require(len(members) == len(FILES)+1, 'Archive member count mismatch')
        require({m.name for m in members} == {'bundle/'+n for n in FILES | {'manifest.json'}}, 'Archive membership mismatch')
        for member in members:
            require(member.isreg() and member.mode == 0o600, 'Unexpected archive member type or mode')
            with tf.extractfile(member) as f:
                data = f.read()
            name = member.name.removeprefix('bundle/')
            require(hashlib.sha256(data).hexdigest() == digest(bundle/name), 'Archive data mismatch')
    verify_bundle(bundle, manifest_sha)
    report = {'output_directory': str(output), 'bundle': str(bundle), 'archive': str(archive),
              'archive_sha256': digest(archive), 'archive_bytes': archive.stat().st_size,
              'manifest_sha256': manifest_sha, 'files_in_manifest': len(FILES),
              'baseline_validation_sha256': BASELINE_SHA,
              'baseline_validation_path': BASELINE,
              'builder_sha256': digest(Path(__file__)), 'fixture_sha256': FIXTURE_SHA,
              'fixture_bytes': FIXTURE_BYTES, 'pi_contacted': False,
              'user_documents_read_or_included': False, 'production_backend_executed': False,
              'linux_arm_build_or_runtime_verified': False,
              'next_stage_requires_permission': 'Pi private-directory upload/build; execute fake-linked tests only'}
    (output/'bundle-report.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.output), indent=2))


if __name__ == '__main__':
    main()
