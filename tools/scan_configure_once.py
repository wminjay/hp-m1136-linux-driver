# SPDX-License-Identifier: GPL-2.0-or-later
"""Plan or apply bounded job settings and release without START.

An already-coordinated service pause is required for execution. This profile
needs no original-image declaration because its wire guard prohibits START.
Exit130 denotes the deliberate pre-start cancellation, not an image result.
"""
import argparse,json,os,resource
from pathlib import Path
from driver_reimplementation.scanner_capture_profile import (CONFIGURATIONS_1200, CONFIGURE_1200_NATIVE_BYTES,
                                                             CONFIGURE_1200_NATIVE_CALLS, RGB_1200)
from driver_reimplementation.scanner_configure import plan,run
from driver_reimplementation.scanner_settings import ScanRect
from driver_reimplementation.usb_lease import usb_lease
from tools.scan_capture_once import read_template,require_paused


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--template',type=Path,required=True);p.add_argument('--template-sha256',required=True)
    p.add_argument('--library',type=Path,required=True);p.add_argument('--library-sha256',required=True)
    p.add_argument('--address',type=int,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--device-lock',type=Path,help='provisioned shared Linux USB lease file')
    p.add_argument('--roi',type=int,nargs=4,required=True)
    p.add_argument('--profile',choices=tuple(CONFIGURATIONS_1200))
    p.add_argument('--execute',action='store_true');a=p.parse_args(argv)
    template=read_template(a.template,a.template_sha256);rect=ScanRect(*a.roi);prepared=plan(template,rect,profile=a.profile)
    if not 1<=a.address<=127:raise ValueError('Current device address required')
    if not a.execute:
        print(json.dumps(dict(result='scan-configuration-plan-only',configuration_only=True,plan=prepared,
            permitted_operations=[6,0,7,1],device_opened=False,native_library_loaded=False),sort_keys=True));return 0
    exact=a.profile is not None
    if exact and (a.device_lock is None or not a.device_lock.is_absolute()):
        raise ValueError('The 1200 dpi profile requires the shared device lease')
    if exact and (a.output.exists() or a.output.is_symlink()):
        raise FileExistsError('The 1200 dpi configuration output already exists')
    budget=(dict(byte_budget=CONFIGURE_1200_NATIVE_BYTES,call_budget=CONFIGURE_1200_NATIVE_CALLS)
            if exact else {})
    resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.umask(0o077)
    with usb_lease(a.device_lock) as lease:
        require_paused(a.address)
        from driver_reimplementation.scanner_linux import Library,LinuxBackend
        library=Library(a.library.resolve(strict=True),a.library_sha256)
        if a.profile==RGB_1200.configuration and RGB_1200.first_image_ms:
            library.first_image_reader()
        lease.begin('scan-settings')
        result=run(a.output,template,rect,lambda:LinuxBackend(library,a.address,**budget),profile=a.profile)
        early_close=(exact and result['result']=='settings-changed-before-lock' and
                     result['guarded_segment_counts']==[1] and not result['native_pending'])
        if (result['configuration_complete'] or early_close) and result['query_local_closed']:
            lease.settle()
    print(json.dumps(result,sort_keys=True),flush=True)
    return 130 if result['configuration_complete'] else 2


if __name__=='__main__':raise SystemExit(main())
