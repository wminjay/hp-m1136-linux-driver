"""Package the corresponding source for the independent Windows print driver."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from tools import build_language_monitor_factory_win32 as monitor
from tools import build_print_ddi_win32 as ddi
from tools import build_print_processor_win32 as processor
from tools import build_print_queue_win32 as queue
from tools import build_status_gui_win32 as status


ROOT = Path(__file__).resolve().parents[1]
NATIVE = Path('driver_reimplementation/native')
LOCAL_INCLUDE = re.compile(rb'^\s*#\s*include\s+"([^"\r\n]+)"', re.M)


def source_files():
    inputs = {NATIVE / name for name in (*monitor.SOURCES, *ddi.NATIVE, *status.SOURCES,
                                         'm1136print.inf', 'm1136print.sdd')}
    inputs.update(NATIVE / f'print_{module}.{extension}' for module in queue.MODULES
                  for extension in ('c', 'h'))
    inputs.update(NATIVE / f'{name}.c' for name in processor.SOURCES)
    inputs.update(Path(name) for name in (*ddi.TEST, 'test_language_monitor_factory_windows.c',
                                          'test_status_gui_layout.c', 'test_status_gui_windows.c'))
    inputs.update(Path('tools') / f'build_{name}_win32.py' for name in
                  ('print_package', 'print_ddi', 'print_queue', 'print_processor', 'language_monitor_factory', 'status_gui'))
    inputs.add(Path('tools/package_print_source.py'))
    inputs.add(Path('driver_reimplementation/licenses/JBIG-GPL-2.0.txt'))
    inputs.add(Path('analysis/reimplementation/print-installation/SOURCE.md'))
    files = {}
    while inputs:
        name = inputs.pop()
        path = ROOT / name
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f'Expected a regular project source file: {name}')
        data = files[name] = path.read_bytes()
        if name.suffix in {'.c', '.h'}:
            for include in LOCAL_INCLUDE.findall(data):
                local = Path(include.decode('ascii'))
                dependency = name.parent / local
                if not dependency.is_relative_to(name.parent) or '..' in dependency.parts:
                    raise ValueError(f'Unexpected local include in {name}: {dependency}')
                # The probe builders copy root test files into the native source staging directory.
                if name.parent == Path('.') and not (ROOT / dependency).is_file():
                    dependency = NATIVE / local
                if dependency not in files:
                    inputs.add(dependency)
    return {name.as_posix(): data for name, data in files.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    files = source_files()
    manifest = {'schema': 'm1136-print-source-v1',
                'files': {name: {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
                          for name, data in sorted(files.items())}}
    files['SOURCE-MANIFEST.json'] = (json.dumps(manifest, indent=2) + '\n').encode('ascii')
    with ZipFile(args.output, 'x') as archive:
        for name, data in sorted(files.items()):
            member = ZipInfo(name)
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, data, compress_type=ZIP_DEFLATED)
    with ZipFile(args.output) as archive:
        if archive.namelist() != sorted(files) or any(archive.read(name) != data for name, data in files.items()):
            raise RuntimeError('Print source ZIP differs from its input tree')
    print(args.output)


if __name__ == '__main__':
    main()
