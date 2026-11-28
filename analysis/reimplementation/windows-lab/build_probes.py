"""Build current independent Windows components for the isolated guest tests."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = HERE / 'builds'
BUILD.mkdir(mode=0o700, exist_ok=False)
CLANG = '/opt/homebrew/Cellar/llvm/20.1.2/bin/clang'
DLLTOOL = '/opt/homebrew/Cellar/llvm/20.1.2/bin/llvm-dlltool'
LINK = '/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link'
LIBPATH = ':'.join(('/opt/homebrew/Cellar/lld/23.1.6/lib',
                    '/opt/homebrew/Cellar/llvm/23.1.6/lib',
                    '/opt/homebrew/Cellar/z3/5.4.1/lib',
                    '/opt/homebrew/Cellar/xz/5.8.4/lib',
                    '/opt/homebrew/Cellar/lz4/1.11.1/lib'))
START = time.monotonic()


def build(job):
    script, arch = job
    label = script.stem.removeprefix('build_').removesuffix('_win32') + '-' + arch
    output = BUILD / label
    args = [sys.executable, str(script), '--output', str(output), '--clang', CLANG,
            '--dlltool', DLLTOOL, '--linker', LINK, '--linker-library-path', LIBPATH]
    if '--arch' in script.read_text(): args += ['--arch', arch]
    if script.name == 'build_twain_win32.py': args += ['--client']
    started = time.monotonic()
    r = subprocess.run(args, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    for name in ('stdout', 'stderr'):
        (BUILD / (label + '.' + name)).write_bytes(getattr(r, name))
    result = dict(label=label, argv=args, wait=r.returncode, seconds=time.monotonic()-started,
                  stdout_sha256=hashlib.sha256(r.stdout).hexdigest(),
                  stderr_sha256=hashlib.sha256(r.stderr).hexdigest())
    print(json.dumps(dict(label=label, wait=r.returncode,
                         error=r.stderr.decode(errors='replace')[-1200:] if r.returncode else '')), flush=True)
    return result


jobs = []
for script in sorted((ROOT / 'tools').glob('build_*win32.py')):
    for arch in (('x86', 'x64') if '--arch' in script.read_text() else ('x86',)):
        jobs.append((script, arch))
records = []
with ThreadPoolExecutor(max_workers=2) as pool:
    for future in as_completed([pool.submit(build, job) for job in jobs]):
        records.append(future.result())
        (HERE / 'build-probe-results.json').write_text(json.dumps(dict(
            elapsed_seconds=time.monotonic()-START, planned=len(jobs), completed=len(records),
            commands=sorted(records, key=lambda x:x['label']), windows_executions=0,
            driver_complete=False), indent=2) + '\n')
assert all(x['wait'] == 0 for x in records)
