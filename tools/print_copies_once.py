"""Plan or execute a reviewed copy test in an already paused window."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import stat
from driver_reimplementation.print_copies_run import COLLATED_BYTES,JOB_BYTES,plan,run


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('job','library','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--library-sha256',required=True);p.add_argument('--address',type=int,required=True)
    p.add_argument('--execute',action='store_true');args=p.parse_args(argv)
    fd=os.open(args.job,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_size not in (JOB_BYTES,COLLATED_BYTES) or s.st_nlink!=1:raise ValueError('Fixed ordinary job file required')
        job=os.pread(fd,s.st_size+1,0)
    finally:os.close(fd)
    preview=plan(job)
    if not args.execute:
        print(json.dumps(dict(result='two-copy-plan-only',plan=preview,device_opened=False,native_library_loaded=False),sort_keys=True));return 0
    from tools.management_once import require_paused
    resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.umask(0o077);require_paused(args.address)
    stopped=False
    def stop(signum,frame):
        nonlocal stopped
        stopped=True
    previous={n:signal.signal(n,stop) for n in (signal.SIGINT,signal.SIGTERM)}
    try:
        from driver_reimplementation.device_linux import DeviceLibrary,DeviceBackend
        library=DeviceLibrary(args.library.resolve(strict=True),args.library_sha256)
        result=run(args.output,job,lambda:DeviceBackend(library,args.address,0),stop=lambda:stopped)
    finally:
        for n,handler in previous.items():signal.signal(n,handler)
    print(json.dumps(result,sort_keys=True),flush=True)
    return 0 if result['counter_confirmed'] else 2


if __name__=='__main__':raise SystemExit(main())
