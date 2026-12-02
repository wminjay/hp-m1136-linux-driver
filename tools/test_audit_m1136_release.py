# SPDX-License-Identifier: GPL-2.0-or-later
"""Synthetic package and archive controls for the M1136 release readback."""
import hashlib
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import unittest

from tools import audit_m1136_release as release


def tar(files, *, compressed=True):
    stream = BytesIO()
    with tarfile.open(fileobj=stream, mode='w:gz' if compressed else 'w') as archive:
        for name, data in files:
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, BytesIO(data))
    return stream.getvalue()


class ReleaseReadback(unittest.TestCase):
    def test_duplicate_and_unsafe_paths_rejected(self):
        for names in (('first', './first'), ('../escaping',), ('/absolute',), ('a\\ambiguous',)):
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, 'Duplicate|Unsafe'):
                release.tar_files(tar([(name, b'x') for name in names]))
        archive = BytesIO()
        with tarfile.open(fileobj=archive, mode='w') as stream:
            link = tarfile.TarInfo('link')
            link.type = tarfile.SYMTYPE
            link.linkname = 'target'
            stream.addfile(link)
        with self.assertRaisesRegex(ValueError, 'member type'):
            release.tar_files(archive.getvalue())

    def test_outer_pin_is_checked_before_parsing(self):
        with self.assertRaisesRegex(ValueError, 'Outer archive SHA-256 mismatch'):
            release.audit(b'invalid archive', '0' * 64, '1', '2', '3', '4')

    @unittest.skipUnless(shutil.which('ar'), 'ar is needed for Debian packages')
    def test_full_archive_and_resealed_source_or_payload_mismatches(self):
        def manifest(files, digest):
            return ''.join(f'{digest(data)}  {name}\n' for name, data in sorted(files.items())).encode()

        def package(name, version, files, *, broken_md5=False, architecture='armhf'):
            control = (f'Package: {name}\nVersion: {version}\nArchitecture: {architecture}\n'
                       'Depends: cups\nDescription: synthetic package\n').encode()
            md5sums = manifest(files, lambda value: hashlib.md5(value, usedforsecurity=False).hexdigest())
            if broken_md5:
                md5sums = b'0' * 32 + md5sums[32:]
            with TemporaryDirectory() as temporary:
                root = Path(temporary)
                parts = {'debian-binary': b'2.0\n', 'control.tar.gz': tar([('control', control), ('md5sums', md5sums)]),
                         'data.tar.gz': tar(files.items())}
                for member, contents in parts.items():
                    (root / member).write_bytes(contents)
                subprocess.run(['ar', '-rcS', 'fixture.deb', *parts], cwd=root, check=True, capture_output=True)
                return (root / 'fixture.deb').read_bytes()

        def bundle(fault=None):
            files = {'README.md': b'readme', 'examples/fixed-gray-1200.xml': b'<example />',
                     'source/build-inputs.tar': tar([('analysis/update.patch', b'patch'),
                                                     ('tools/build_deb.sh', b'builder')], compressed=False)}
            for location, dv, av in (('packages', '2', '4'), ('rollback', '1', '3')):
                source = {'driver_reimplementation/licenses/JBIG-GPL-2.0.txt': b'notice',
                          'driver_reimplementation/native/m1136-cups.ppd': b'ppd',
                          'device_protocol.py': b'# SPDX-License-Identifier: GPL-2.0-or-later',
                          'tools/m1136_gziptoany.py': b'gzip source'}
                binaries = {'usr/share/doc/m1136-independent/JBIG-GPL-2.0.txt': b'notice',
                            'usr/share/ppd/m1136-independent/m1136.ppd': b'ppd',
                            release.RUNTIME + 'device_protocol.py': source['device_protocol.py'],
                            release.RUNTIME + 'cups/filter/gziptoany': b'gzip source'}
                if fault == 'source mismatch' and location == 'packages':
                    source['tools/m1136_gziptoany.py'] = b'changed independently of deb'
                files[f'source/{release.DRIVER}_{dv}_source.tar.gz'] = tar(
                    [(f'{release.DRIVER}-{dv}/{name}', data) for name, data in source.items()])
                files[f'{location}/{release.DRIVER}_{dv}_armhf.deb'] = package(
                    release.DRIVER, dv, binaries, broken_md5=fault == 'bad payload checksum',
                    architecture='amd64' if fault == 'wrong architecture' else 'armhf')
                prefix = f'usr/share/doc/{release.AIRSANE}/'
                companion = {prefix + name: b'contents' for name in ('LICENSE', 'copyright', 'README', 'AirSane-v0.4.16.tar.gz')}
                companion.update({prefix + 'update.patch': b'changed patch' if fault == 'patch mismatch' else b'patch',
                                  prefix + 'build_deb.sh': b'builder'})
                files[f'{location}/{release.AIRSANE}_{av}_armhf.deb'] = package(release.AIRSANE, av, companion)
            if fault == 'extra artifact':
                files['source/extra.bin'] = b'not in the candidate inventory'
            files['SHA256SUMS'] = manifest(files, release.sha)
            return tar([(f'{release.ROOT}/{name}', data) for name, data in files.items()])

        data = bundle()
        report = release.audit(data, release.sha(data), '2', '4', '1', '3')
        self.assertEqual(report['archive_files'], 9)
        self.assertEqual(report['driver_packages'][0]['exact_installed_source_copies'], 4)
        self.assertEqual(report['airsane_packages'][0]['exact_installed_build_inputs'], 2)
        self.assertFalse(report['driver_packages'][0]['has_package_copyright'])
        for fault, message in (('source mismatch', 'Installed file differs'), ('patch mismatch', 'Installed file differs'),
                               ('bad payload checksum', 'Checksum mismatch'), ('wrong architecture', 'identity mismatch'),
                               ('extra artifact', 'Unexpected candidate archive inventory')):
            with self.subTest(fault=fault):
                data = bundle(fault)
                with self.assertRaisesRegex(ValueError, message):
                    release.audit(data, release.sha(data), '2', '4', '1', '3')


if __name__ == '__main__':
    unittest.main()
