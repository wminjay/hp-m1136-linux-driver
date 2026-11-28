#!/usr/bin/env python3
"""Run a bounded, read-only static-analysis experiment on copied Ghidra projects."""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import os
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'analysis/full-driver/recovery-20261104'
MODULES = {
    'hpmgc': ('HPM1210GC.dll-14c-346efc7fba', 'HPM1210GC.dll', '1004523d'),
    'ltwvc': ('Ltwvc15u.dll-14c-8a58f8418e', 'Ltwvc15u.dll', '10074db0'),
    'wdf': ('WdfCoInstaller01009.dll-14c-7a6bf1f950', 'WdfCoInstaller01009.dll', '0200c509'),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('module', choices=MODULES)
    ap.add_argument('mode')
    ap.add_argument('--seconds', type=int, default=120)
    ap.add_argument('--name')
    args = ap.parse_args()
    if not 1 <= args.seconds <= 1200:
        ap.error('seconds must be 1..1200')
    name = args.name or args.mode
    if Path(name).name != name:
        ap.error('output name must be a single path component')
    dest = OUT/name
    dest.mkdir(exist_ok=False)
    project, program, addr = MODULES[args.module]
    cmd = [str(ROOT/'toolchain/ghidra_12.2_PUBLIC/support/analyzeHeadless'),
           str(OUT/'projects'), project, '-process', program, '-noanalysis', '-readOnly',
           '-scriptPath', str(ROOT/'tools'), '-postScript', 'RecoverFailures.java',
           str(dest), args.mode, str(args.seconds), addr, '-max-cpu', '2']
    env = {**os.environ, 'JAVA_HOME': '/opt/homebrew/opt/openjdk@26/libexec/openjdk.jdk/Contents/Home',
           'GHIDRA_HEADLESS_MAXMEM': '2G'}
    script = (ROOT/'tools/RecoverFailures.java').read_bytes()
    (dest/'RecoverFailures.java.snapshot').write_bytes(script)
    record = {'started': datetime.datetime.now().astimezone().isoformat(), 'command': cmd,
              'script_sha256': hashlib.sha256(script).hexdigest(), 'read_only': True}
    started = time.monotonic()
    with (OUT/(name+'.log')).open('w') as log:
        child = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        try:
            record['exit_code'] = child.wait(timeout=args.seconds+60)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            record['interrupted'] = type(exc).__name__
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
    record['elapsed_seconds'] = round(time.monotonic()-started, 3)
    (dest/'attempt.json').write_text(json.dumps(record, indent=2)+'\n')
    result = dest/'result.txt'
    print(name, result.read_text() if result.exists() else 'No result; inspect log')


if __name__ == '__main__':
    main()
