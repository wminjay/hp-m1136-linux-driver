# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the CUPS copy boundary in the preloaded offline Bookworm container."""

import argparse
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LAYOUT = HERE.parent / 'linux-print-layout'
NATIVE = Path('driver_reimplementation/native')
LEGACY = 'ba64954fd2ebf13c364f3a2e5591fa1806571f40'
IMAGE = 'm1136-ipp-layout-native-env:local'
NATIVE_FILES = ('print_cups_filter.c', 'print_job.c', 'print_job.h', 'm1136-cups.ppd', 'print_pdf_ranges.cc')


def git(*args):
    return subprocess.check_output(('git', '-C', str(ROOT), *args))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', action='store_true', help='verify the archived 32-raster-page rejection')
    parser.add_argument('--image', default=IMAGE, help='already-loaded Bookworm lab image')
    args = parser.parse_args()
    with TemporaryDirectory(prefix='m1136-copy-boundary-') as temporary:
        stage = Path(temporary)
        source = stage / 'source'
        source.mkdir()
        revision = LEGACY if args.baseline else git('rev-parse', 'HEAD').decode().strip()
        files = git('archive', revision, 'driver_reimplementation', 'tools/print_jbig_decode_reference.c')
        with tarfile.open(fileobj=io.BytesIO(files)) as archive:
            archive.extractall(source, filter='data')
        # Replay the working native files, including a candidate before it is committed.
        if not args.baseline:
            for name in NATIVE_FILES:
                shutil.copyfile(ROOT / NATIVE / name, source / NATIVE / name)
        for name in NATIVE_FILES:
            print(hashlib.sha256((source / NATIVE / name).read_bytes()).hexdigest(), name, flush=True)
        shutil.copyfile(ROOT / 'analysis/reference-source/jbigkit-2.2/jbigkit-2.2.tar.gz', source / 'jbigkit-2.2.tar.gz')
        shutil.copyfile(LAYOUT / 'lab.sh', stage / 'lab.sh')
        shutil.copyfile(LAYOUT / 'verify.py', stage / 'layout.py')
        shutil.copyfile(HERE / 'verify.py', stage / 'verify.py')
        lima = ('limactl', 'shell', 'default', '--', 'nerdctl')
        subprocess.run((*lima, 'image', 'inspect', args.image, '--format', '{{.Id}} {{.Architecture}}'), check=True)
        bundle = stage / 'inputs.tar'
        with tarfile.open(bundle, 'w', format=tarfile.USTAR_FORMAT) as archive:
            for name in ('source', 'lab.sh', 'verify.py', 'layout.py'):
                archive.add(stage / name, arcname=name)
        with bundle.open('rb') as input_file:
            subprocess.run((*lima, 'run', '--rm', '--pull=never', '--network', 'none', '-i',
                            '-e', 'M1136_ISOLATED_AUDIT=1', '-e', 'M1136_LAYOUT_NATIVE_RANGES=1',
                            '-e', 'M1136_LAYOUT_PDF_STDIN=0',
                            '-e', f'M1136_COPY_EXPECT_BASELINE={int(args.baseline)}', args.image,
                            'sh', '-ec', 'mkdir -p /tmp/m1136-layout; cd /tmp/m1136-layout; tar -xf -; exec sh lab.sh'),
                           stdin=input_file, check=True, timeout=300)


if __name__ == '__main__':
    main()
