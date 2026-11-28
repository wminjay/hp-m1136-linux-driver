#!/usr/bin/env python3
"""Separately authorized Linux integration ONLY: one normal pinned fake child.

After observed fake success, perform one prescribed same-root/new-ID refusal
check. No second child is permitted. Unexpected/unknown outcomes stop this run.
No production, USB, service, build/install, recovery or automatic retry path.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import signal
import struct
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from driver_reimplementation.print_linux_parent import LinuxOfflineController,make_policy
from driver_reimplementation.print_native_plan import NativeTarget,make_plan
from driver_reimplementation.print_transaction import VerifiedJob
from driver_reimplementation.print_export import read_regular

JOB_SHA='5fdd2ce82d546594c6ea2332176c30d5fe8803450bb4eb6627211ad3c8428623'
MANIFEST_SHA='2dc06d8992cace8d331654711c02cd788f7c1f3e416b88f9b10ee21c07492b4d'
BUILD_SHA='5e8014f5ef6c94b7fefa7260567fb42abe9eae9410d9c4797c42360fbf47c753'

def linux_platform_ok():
    return (platform.system(),platform.machine(),struct.calcsize('P'),os.geteuid())==('Linux','armv6l',4,1000)

def sha(data):return hashlib.sha256(data).hexdigest()
def save(path,data):
    with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
def save_json(path,value):save(path,(json.dumps(value,indent=2,sort_keys=True)+'\n').encode())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute-offline',action='store_true')
    parser.add_argument('--output-dir',type=Path);parser.add_argument('--build',type=Path)
    args=parser.parse_args()
    if not args.execute_offline:parser.print_help();return 0
    if args.output_dir is None or args.build is None:parser.error('Explicit new output directory and reviewed fake source build required')
    os.umask(0o077);state={'controller':None,'stop':False}
    def stopped(_sig,_frame):
        state['stop']=True
        if state['controller'] is not None:state['controller'].request_stop()
    signal.signal(signal.SIGINT,stopped);signal.signal(signal.SIGTERM,stopped)
    try:
        if not linux_platform_ok():
            raise ValueError('Only separately approved Pi fake integration')
        if not args.output_dir.is_absolute() or not args.build.is_absolute() or os.path.lexists(args.output_dir):
            raise ValueError('Absolute paths and new output required')
        inputs=ROOT/'fixtures'
        manifest=read_regular(inputs/'manifest.json',maximum=128*1024)
        job=read_regular(inputs/'offline-only.job',maximum=2807)
        verified=VerifiedJob(manifest,job,MANIFEST_SHA,JOB_SHA,2807)
        if sha(read_regular(args.build,maximum=2*1024*1024))!=BUILD_SHA:raise ValueError('Only fixed normal ARM fake CLI')
        if state['stop']:raise ValueError('Stop before preparation')
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        args.output_dir.mkdir(mode=0o700)
        root=args.output_dir/'registry';root.mkdir(mode=0o700)
        save_json(args.output_dir/'intent.json',dict(scope='one fake child plus same-root refusal',job_sha256=JOB_SHA,
                  manifest_sha256=MANIFEST_SHA,build_sha256=BUILD_SHA,production_execution_enabled=False))
        results=[]
        for index in (1,2):
            if state['stop']:raise ValueError('Stopped; no next control')
            bundle=args.output_dir/('input-'+str(index));bundle.mkdir(mode=0o700)
            fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
            try:plan=make_plan(verified,fd,approval=bytes([index])*32,
                              target=NativeTarget(1,7,(1,2),'TEST-M1136',100,1000),offline_test=True)
            finally:os.close(fd)
            for name,data in (('manifest.json',manifest),('offline-only.job',job),('plan.bin',plan)):save(bundle/name,data)
            policy=make_policy(root,plan_sha256=sha(plan),build_sha256=BUILD_SHA)
            save(args.output_dir/('policy-'+str(index)+'.json'),policy)
            control=LinuxOfflineController(policy,expected_policy_sha256=sha(policy));state['controller']=control
            if state['stop']:control.request_stop()
            result=control.run(bundle=bundle,build=args.build);results.append(result)
            save_json(args.output_dir/('result-'+str(index)+'.json'),result)
            if index==1:
                if result['status']!='fake-normal-observed' or not result['spawn_returned'] or not result['child_exit_observed'] or result['child_returncode']!=0:
                    raise ValueError('Unexpected or unknown first result; no next control')
                seal=(root/'parent.once').read_bytes()
            else:
                if result['spawn_attempted'] or result['status']!='unknown' or not result['seal_exists_refusal_observed'] or (root/'parent.once').read_bytes()!=seal:
                    raise ValueError('Same-root refusal check failed')
        report=dict(scope='Linux fake integration only',native_children_observed=1,new_id_refused_without_spawn=True,
                    results=results,device_print_verified=False,production_execution_enabled=False,safe_to_retry=False,
                    loaded_dependencies_attested=False,authorization='external approval required; not established by this report')
        save_json(args.output_dir/'report.json',report);print(json.dumps(report,sort_keys=True));return 0
    except BaseException:
        print('Integration stopped: preserve output, no automatic rerun or live authority.',file=sys.stderr)
        return 2

if __name__=='__main__':raise SystemExit(main())
