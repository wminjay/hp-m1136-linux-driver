# SPDX-License-Identifier: GPL-2.0-or-later
"""Plan or perform one bounded Gray8 or RGB8 capture on the fixed Pi.

Execution requires the four coordinated services already inactive. The caller
must establish the maintenance window and a non-sensitive source first. A new
output directory is mandatory, even for failures; this tool never retries.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import stat
import struct

from driver_reimplementation.scanner_capture_run import plan,run
from driver_reimplementation.scanner_capture import PROFILES,RESOLUTIONS
from driver_reimplementation.scanner_settings import ScanRect
from driver_reimplementation import scanner_capture_profile as full_platen
from driver_reimplementation.usb_lease import usb_lease
from tools import scan_capture_package as package


CANCELLED = ('scan-cancelled-and-closed', 'cancelled-before-open', 'cancelled-after-settings')


class ScanWindowBusy(ValueError):
    """Legacy scanners or printers still own the maintenance window."""


def read_template(path,pin):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_size!=100 or s.st_nlink!=1:raise ValueError('100-byte ordinary settings file required')
        data=os.pread(fd,101,0)
        if len(data)!=100 or hashlib.sha256(data).hexdigest()!=pin:raise ValueError('Reviewed settings hash mismatch')
        return data
    finally:os.close(fd)


def require_legacy_idle():
    from tools.print_first_page_issue import unit_states
    if any(row['ActiveState']!='inactive' or row.get('Job') for row in unit_states(masked_boot=True).values()):
        raise ScanWindowBusy('Coordinated service pause required')


def require_scanner_identity(address):
    usb=Path('/sys/bus/usb/devices/1-1.3')
    for leaf,value in dict(idVendor='03f0',idProduct='042a',serial='000000000QHDAGR6PR1a',busnum='1',devnum=str(address),
                           bConfigurationValue='1',bNumInterfaces='3').items():
        if (usb/leaf).read_text().strip()!=value:raise ValueError('Fixed device cache changed')
    if hashlib.sha256((usb/'descriptors').read_bytes()).hexdigest()!='e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20':
        raise ValueError('Device descriptors changed')


def require_pi_account(uid):
    host = os.uname()
    if (host.nodename,host.machine,os.getuid(),os.geteuid(),struct.calcsize('P'))!=('printpi','armv6l',uid,uid,4):
        raise PermissionError('Expected ordinary account on the fixed Pi')


def require_paused(address):
    require_pi_account(1000)
    require_legacy_idle()
    require_scanner_identity(address)


def qualified_start(receipt_fd,address,library_pin,capture):
    """Pin the receipt before USB I/O and carry that connection through SET."""
    connected=None

    def authorize():
        nonlocal connected
        require_scanner_identity(address)
        node=package.usb_node_identity(address)
        info=os.stat('/sys/bus/usb/devices/1-1.3')
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0:
            raise ValueError('Fixed scanner port identity changed')
        port=(info.st_dev,info.st_ino)
        if connected is None:
            qualified_node=node
        else:
            qualified_node,qualified_port=connected
            if node[:3]!=qualified_node[:3] or port!=qualified_port:
                raise ValueError('Qualified USB connection changed before START')
        # Re-read the same pinned receipt at START. Our own successful USB
        # transfers can advance ctime after the first, pre-traffic check.
        package.require_qualification(receipt_fd,package.kernel_boot_id(),address,
                                      qualified_node,library_pin,capture)
        connected=(qualified_node,port)

    return authorize


def rgb_qualified_start(receipt_fd,consumption_fd,receipt_pin,package_pin,address,library_pin,capture):
    def authorize():
        require_scanner_identity(address)
        node=package.usb_node_identity(address)
        info=os.stat('/sys/bus/usb/devices/1-1.3')
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0:
            raise ValueError('Fixed scanner port identity changed')
        package.require_rgb_qualification(receipt_fd,receipt_pin,package.kernel_boot_id(),address,node,library_pin,capture)
        package.require_rgb_consumption(consumption_fd,receipt_pin,package_pin,(info.st_dev,info.st_ino))
    return authorize


@contextmanager
def capture_cancellation():
    stopped=False
    def stop(signum,frame):
        nonlocal stopped
        stopped=True
    previous={number:signal.signal(number,stop) for number in (signal.SIGINT,signal.SIGTERM)}
    try:
        yield lambda:stopped
    finally:
        for number,handler in previous.items():signal.signal(number,handler)


def execute_capture(output, data, rect, address, library_path, library_pin, device_lock, *,
                    mode, dpi, expected_width=None, expected_rows=None, admit=None, profile=None,qualification_fd=None,
                    rgb_consumption_fd=None,rgb_qualification_pin=None,rgb_capture_package_pin=None):
    edges=(rect.top,rect.left,rect.bottom,rect.right)
    rgb=profile==full_platen.RGB_1200.capture
    roi_1200=full_platen.reviewed_1200(full_platen.CAPTURES_1200,profile,mode,dpi,edges)
    candidate=not roi_1200 and full_platen.selected(profile,mode,dpi,edges)
    if qualification_fd is not None and not roi_1200:
        raise ValueError('Qualification receipt requires the 1200 dpi capture profile')
    if not rgb and any(value is not None for value in (rgb_consumption_fd,rgb_qualification_pin,rgb_capture_package_pin)):
        raise ValueError('RGB qualification fields require the RGB 1200 dpi capture profile')
    authorize_start=None
    if roi_1200:
        if type(qualification_fd) is not int or qualification_fd<3 or device_lock is None or not device_lock.is_absolute():
            raise ValueError('1200 dpi capture requires the inherited qualification receipt and shared lease')
        preview=plan(data,rect,expected_rows,expected_width,mode=mode,dpi=dpi,profile=profile)
        if rgb:
            if (type(rgb_consumption_fd) is not int or rgb_consumption_fd<3 or rgb_consumption_fd==qualification_fd or
                    not package.sha256_pin(rgb_qualification_pin) or not package.sha256_pin(rgb_capture_package_pin)):
                raise ValueError('RGB 1200 dpi capture requires the inherited consumption record and exact receipt pins')
            authorize_start=rgb_qualified_start(qualification_fd,rgb_consumption_fd,rgb_qualification_pin,
                                               rgb_capture_package_pin,address,library_pin,preview)
        else:
            authorize_start=qualified_start(qualification_fd,address,library_pin,preview)
    elif candidate:
        plan(data,rect,expected_rows,expected_width,mode=mode,dpi=dpi,profile=profile)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.umask(0o077)
    with capture_cancellation() as stopped:
        with usb_lease(device_lock) as lease:
            (require_paused if admit is None else admit)(address)
            if authorize_start is not None:authorize_start()
            if candidate:
                full_platen.require_capture_space(Path(output).parent)
            from driver_reimplementation.scanner_linux import Library,LinuxBackend
            library=Library(library_path.resolve(strict=True),library_pin)
            if roi_1200 and roi_1200.first_image_ms:
                library.first_image_reader()  # Reject an old ABI before GET or an owned phase.
            capture_backend_factory = None
            query_backend_factory=lambda:LinuxBackend(library,address)
            if candidate:
                capture_backend_factory=lambda:LinuxBackend(
                    library,address,byte_budget=full_platen.NATIVE_BYTES,call_budget=full_platen.NATIVE_CALLS)
            if roi_1200:
                query_backend_factory=lambda:LinuxBackend(library,address,byte_budget=full_platen.CONFIGURE_1200_NATIVE_BYTES,
                                                          call_budget=full_platen.CONFIGURE_1200_NATIVE_CALLS)
                timing=dict(first_image_ms=roi_1200.first_image_ms) if roi_1200.first_image_ms else {}
                capture_backend_factory=lambda:LinuxBackend(library,address,byte_budget=roi_1200.native_bytes,
                                                            call_budget=roi_1200.native_calls,**timing)
            lease.begin('scan-query')
            result=run(output,data,rect,query_backend_factory,expected_rows=expected_rows,expected_width=expected_width,
                       stop=stopped,mode=mode,dpi=dpi,before_lock=lambda:lease.begin('scan'),profile=profile,
                       capture_backend_factory=capture_backend_factory,authorize_start=authorize_start)
            if (result['result'] in (*CANCELLED, 'scan-complete-and-closed',
                                     'settings-changed-before-lock','scan-rejected-and-closed') and
                    result['protocol_ownership']=='none' and result['local_closed'] and result['query_local_closed'] and
                    not result['native_pending']):
                lease.settle()
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--template',type=Path,required=True);parser.add_argument('--template-sha256',required=True)
    parser.add_argument('--library',type=Path,required=True);parser.add_argument('--library-sha256',required=True)
    parser.add_argument('--address',type=int,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--device-lock',type=Path,help='provisioned shared Linux USB lease file')
    parser.add_argument('--roi',type=int,nargs=4,metavar=('TOP','LEFT','BOTTOM','RIGHT'),required=True)
    parser.add_argument('--mode',choices=tuple(PROFILES),default='Gray8')
    parser.add_argument('--dpi',type=int,choices=(*RESOLUTIONS,1200),default=150)
    parser.add_argument('--profile',choices=(full_platen.NAME,full_platen.CAPTURE_1200,full_platen.RGB_1200.capture))
    parser.add_argument('--qualification-fd',type=int,help=argparse.SUPPRESS)
    parser.add_argument('--rgb-consumption-fd',type=int,help=argparse.SUPPRESS)
    parser.add_argument('--rgb-qualification-sha256',help=argparse.SUPPRESS)
    parser.add_argument('--rgb-capture-package-sha256',help=argparse.SUPPRESS)
    parser.add_argument('--expected-width',type=int);parser.add_argument('--expected-rows',type=int)
    parser.add_argument('--source-kind',choices=('non-sensitive','empty'))
    parser.add_argument('--execute',action='store_true')
    args=parser.parse_args(argv)
    data=read_template(args.template,args.template_sha256);rect=ScanRect(*args.roi)
    preview=plan(data,rect,args.expected_rows,args.expected_width,mode=args.mode,dpi=args.dpi,profile=args.profile)
    if not 1<=args.address<=127:raise ValueError('Current device address required')
    if not args.execute:
        print(json.dumps(dict(result='scan-plan-only',plan=preview,address=args.address,output=str(args.output),
            library_sha256=args.library_sha256,native_library_loaded=False,device_opened=False),sort_keys=True));return 0
    if args.source_kind is None:raise ValueError('Non-sensitive original/empty-glass information required')
    result=execute_capture(args.output,data,rect,args.address,args.library,args.library_sha256,args.device_lock,
                           mode=args.mode,dpi=args.dpi,expected_width=args.expected_width,expected_rows=args.expected_rows,
                           profile=args.profile,qualification_fd=args.qualification_fd,
                           rgb_consumption_fd=args.rgb_consumption_fd,rgb_qualification_pin=args.rgb_qualification_sha256,
                           rgb_capture_package_pin=args.rgb_capture_package_sha256)
    # Image and wire bytes remain in the private directory. The caller receives
    # only metadata after the writer has closed its known files and directory.
    print(json.dumps(dict(result,source_kind_declared=args.source_kind),sort_keys=True),flush=True)
    return 0 if result['result']=='scan-complete-and-closed' else 130 if result['result'] in CANCELLED else 2


if __name__=='__main__':raise SystemExit(main())
