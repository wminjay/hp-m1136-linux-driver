#!/usr/bin/env python3
"""Explicit OFFLINE execution of pinned fake builds. No live activation option."""
import argparse
import json
import os
from pathlib import Path
import resource
import signal
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from driver_reimplementation.print_parent_rehearsal import OfflineController
from driver_reimplementation.print_transaction import _private, _read_at


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute-offline', action='store_true')
    parser.add_argument('--policy', type=Path)
    parser.add_argument('--policy-sha256')
    parser.add_argument('--bundle', type=Path)
    parser.add_argument('--build', type=Path)
    args = parser.parse_args()
    if not args.execute_offline:
        parser.print_help()
        return 0  # No policy/files/process are opened in the default preview.
    if None in (args.policy,args.policy_sha256,args.bundle,args.build):
        parser.error('Explicit policy/pin/bundle/build required')
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    state = {'controller':None, 'stop':False}
    def stopped(_signal,_frame):
        state['stop'] = True
        if state['controller'] is not None: state['controller'].request_stop()
    signal.signal(signal.SIGINT,stopped)
    signal.signal(signal.SIGTERM,stopped)
    try:
        policy_path = args.policy.absolute()
        directory = os.open(policy_path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            _private(directory,True)
            data = _read_at(directory,policy_path.name,4096)
        finally:
            os.close(directory)  # Never retry an uncertain close.
        controller = OfflineController(data,expected_policy_sha256=args.policy_sha256)
        state['controller'] = controller
        if state['stop']: controller.request_stop()
        result = controller.run(bundle=args.bundle.absolute(),build=args.build.absolute())
        print(json.dumps(result,sort_keys=True))
        sys.stdout.flush()
        return 0 if result['status']=='fake-normal-observed' else 1
    except BaseException:
        # Do not print arbitrary exception/source text or infer no child exists.
        print('Offline parent refused/receipt lost; no retry or restoration authority.',file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
