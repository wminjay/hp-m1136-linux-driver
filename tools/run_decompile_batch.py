#!/usr/bin/env python3
"""Resumable, serial, local-only Ghidra batch over the inventoried driver code groups.
No vendor binaries are executed. Native Ghidra analyzes them as data.
"""
from pathlib import Path
import argparse
import datetime
import fcntl
import json
import os
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'analysis/full-driver'
HEADLESS = ROOT / 'toolchain/ghidra_12.2_PUBLIC/support/analyzeHeadless'


def timestamp():
    return datetime.datetime.now().astimezone().isoformat()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--limit', type=int, default=0, help='0 = all code groups')
    args = ap.parse_args()
    lock = (BASE / 'batch.lock').open('w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('Another batch is already running')
    (BASE / 'batch.pid').write_text(str(os.getpid())+'\n')
    modules = json.loads((BASE / 'modules.json').read_text())
    status = {'pid': os.getpid(), 'started': timestamp(), 'state': 'running',
              'tool': 'Ghidra 12.2 / Java 26 / native mac_arm_64 decompiler',
              'scope': '71 inventoried code groups; same-code localization variants share output',
              'limits': {'max_cpu': 2, 'heap': '2G', 'analysis_seconds_per_module': 120,
                         'decompile_seconds_per_function': 5, 'decompile_seconds_per_module': 240,
                         'wall_seconds_per_module': 450},
              'modules': [{'id': m['id'], 'source': m['path'], 'role_hint': m['role_hint'], 'state': 'pending'} for m in modules]}
    (BASE / 'logs').mkdir(exist_ok=True)
    projects = BASE / 'ghidra-projects'
    projects.mkdir(exist_ok=True)
    child = None
    interrupted = False

    def update():
        status['updated'] = timestamp()
        status['totals'] = {key: sum(m.get('counts', {}).get(key, 0) for m in status['modules'])
                            for key in ('identified_functions', 'decompiled', 'failed', 'budget_skipped', 'thunks_or_external')}
        status['finished_modules'] = sum(m['state'] in ('exported', 'partial', 'failed') for m in status['modules'])
        tmp = BASE / 'progress.json.tmp'
        tmp.write_text(json.dumps(status, ensure_ascii=False, indent=2))
        tmp.replace(BASE / 'progress.json')
        rows = ['# 批量反编译进度', '', f"状态：{status['state']}；更新时间：{status['updated']}；PID：{status['pid']}", '',
                '识别函数数不是原始源码函数总数；exported 也不代表人工理解或功能验证。', '',
                '| 代码组 | 状态 | 识别函数 | 已生成伪代码 | 失败/预算跳过 |', '|---|---|---:|---:|---:|']
        for m in status['modules']:
            c = m.get('counts', {})
            rows.append(f"| `{m['id']}` | {m['state']} | {c.get('identified_functions', '')} | {c.get('decompiled', '')} | {c.get('failed', 0)+c.get('budget_skipped', 0)} |")
        (BASE / 'PROGRESS.md').write_text('\n'.join(rows)+'\n')

    def stop(signum, frame):
        nonlocal interrupted
        interrupted = True
        if child is not None and child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    env = {**os.environ, 'JAVA_HOME': '/opt/homebrew/opt/openjdk@26/libexec/openjdk.jdk/Contents/Home',
           'GHIDRA_HEADLESS_MAXMEM': '2G'}
    attempted = 0
    update()
    for m, entry in zip(modules, status['modules']):
        dest = BASE / 'decompiled' / m['id']
        summary = dest / 'summary.json'
        if summary.exists():
            entry['counts'] = json.loads(summary.read_text())
            entry['state'] = 'partial' if entry['counts']['failed'] or entry['counts']['budget_skipped'] else 'exported'
            entry['reused_existing_export'] = True
            update()
            continue
        if interrupted or (args.limit and attempted >= args.limit):
            break
        attempted += 1
        dest.mkdir(parents=True, exist_ok=True)
        cmd = [str(HEADLESS), str(projects), m['id'], '-import', str(ROOT / m['path']),
               '-overwrite', '-scriptPath', str(ROOT / 'tools'), '-postScript', 'ExportDriver.java', str(dest),
               '-analysisTimeoutPerFile', '120', '-max-cpu', '2']
        entry.update(state='running', started=timestamp(), command=cmd)
        update()
        print(f"START {attempted} {m['id']}", flush=True)
        started = time.monotonic()
        log_path = BASE / 'logs' / (m['id']+'.log')
        with log_path.open('w') as log:
            child = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env,
                                     stdin=subprocess.DEVNULL, start_new_session=True)
            try:
                rc = child.wait(timeout=450)
                entry['exit_code'] = rc
            except subprocess.TimeoutExpired:
                entry['error'] = '450-second module wall time exceeded'
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
            child = None
        entry['elapsed_seconds'] = round(time.monotonic()-started, 2)
        entry['finished'] = timestamp()
        entry['state'] = 'interrupted' if interrupted else 'failed'
        if summary.exists():
            entry['counts'] = json.loads(summary.read_text())
            log_text = log_path.read_text(errors='replace').lower()
            entry['analysis_timeout_reported'] = 'analysis timed out' in log_text or 'analysis timeout' in log_text
            entry['state'] = 'partial' if (entry['counts']['failed'] or entry['counts']['budget_skipped'] or
                                          entry['analysis_timeout_reported'] or entry.get('exit_code') != 0) else 'exported'
        update()
        print(f"END {m['id']} {entry['state']} {entry['elapsed_seconds']}s", flush=True)
    status['state'] = 'interrupted' if interrupted else ('complete' if all(m['state'] != 'pending' for m in status['modules']) else 'paused-at-limit')
    status['finished'] = timestamp()
    update()
    print(f"BATCH {status['state']}: {status['totals']}", flush=True)


if __name__ == '__main__':
    main()
