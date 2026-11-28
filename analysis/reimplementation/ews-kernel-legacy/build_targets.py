"""Build separate targets without installing or executing kernel artifacts."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
DYLD = '/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'


def main():
    work = HERE/'builds-v1'
    work.mkdir(mode=0o700)
    targets = [(os, arch, '19041') for os in ('7', '10') for arch in ('x86', 'x64')]
    targets.append(('10', 'x64', '26100'))

    def build(target):
        windows, arch, kit = target
        label = 'win'+windows+'-'+arch+'-'+kit
        wdk = 'wdk-19041.5738' if kit == '19041' else 'wdk-x64-10.0.26100.6584'
        sdk = 'sdk-cpp-10.0.19041.5' if kit == '19041' else 'sdk-cpp-10.0.26100.3916'
        argv = [sys.executable, str(ROOT/'tools/build_ews_kernel.py'),
                '--output', str(work/label), '--wdk', str(ROOT/'toolchain/windows-driver-lab'/wdk),
                '--sdk', str(ROOT/'toolchain/windows-driver-lab'/sdk), '--arch', arch,
                '--minimum-windows', windows, '--kit-version', '10.0.'+kit+'.0',
                '--clang', '/opt/homebrew/Cellar/llvm/20.1.2/bin/clang',
                '--linker', '/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link',
                '--linker-library-path', DYLD]
        start = time.monotonic()
        result = subprocess.run(argv, capture_output=True, timeout=180)
        row = dict(label=label, argv=argv, wait=result.returncode, seconds=time.monotonic()-start)
        for name in ('stdout', 'stderr'):
            data = getattr(result, name)
            (work/(label+'.'+name)).write_bytes(data)
            row[name+'_sha256'] = hashlib.sha256(data).hexdigest()
        return row

    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(build, targets))
    (HERE/'build-target-results.json').write_text(json.dumps(rows, indent=2)+'\n')
    print(json.dumps([dict(label=r['label'], wait=r['wait']) for r in rows]))


if __name__ == '__main__':
    main()
