# SPDX-License-Identifier: GPL-2.0-or-later
"""Plan or execute fixed read queries on the ordinary Pi process."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import struct
from driver_reimplementation.management_run import plan,run
from driver_reimplementation.usb_lease import usb_lease


def require_paused(address):
    from tools.print_first_page_issue import unit_states
    if (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))!=('printpi','armv6l',1000,1000,4):
        raise ValueError('Ordinary fixed Pi process required')
    if any(row['ActiveState']!='inactive' or row.get('Job') for row in unit_states(masked_boot=True).values()):
        raise ValueError('Coordinated service pause required')
    usb=Path('/sys/bus/usb/devices/1-1.3')
    for leaf,value in dict(idVendor='03f0',idProduct='042a',serial='000000000QHDAGR6PR1a',busnum='1',devnum=str(address),
                           bConfigurationValue='1',bNumInterfaces='3').items():
        if (usb/leaf).read_text().strip()!=value:raise ValueError('Fixed device cache changed')
    if hashlib.sha256((usb/'descriptors').read_bytes()).hexdigest()!='e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20':
        raise ValueError('Device descriptors changed')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--library',type=Path,required=True);parser.add_argument('--library-sha256',required=True)
    parser.add_argument('--address',type=int,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--device-lock',type=Path,help='provisioned shared Linux USB lease file')
    query = parser.add_mutually_exclusive_group()
    query.add_argument('--printer-status',action='store_true',help='read only PJL INFO STATUS with notice and code details')
    query.add_argument('--product-status',action='store_true',help='read only the EWS product status endpoint')
    query.add_argument('--product-config',action='store_true',help='read product identifiers from the EWS configuration endpoint')
    query.add_argument('--product-usage',action='store_true',help='read only EWS printer total impressions')
    query.add_argument('--media-handling',action='store_true',help='read only the EWS media handling endpoint')
    query.add_argument('--media-details',action='store_true',help='report device defaults and the media reported for each input tray')
    query.add_argument('--discovery-tree',action='store_true',help='list resources reported by the EWS discovery endpoint')
    query.add_argument('--scanner-status',action='store_true',help='read only the EWS scanner status endpoint')
    parser.add_argument('--execute',action='store_true');args=parser.parse_args(argv)
    selection = dict(product_status=args.product_status, product_config=args.product_config, product_usage=args.product_usage,
                     media_handling=args.media_handling, media_details=args.media_details,
                     discovery_tree=args.discovery_tree, scanner_status=args.scanner_status,
                     printer_status=args.printer_status)
    if type(args.address) is not int or not 1<=args.address<=127:raise ValueError('Fresh device address required')
    if not args.execute:
        print(json.dumps(dict(result='management-plan-only',
                              plan=plan(**selection),
                              native_library_loaded=False,device_opened=False),sort_keys=True));return 0
    resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.umask(0o077)
    stopped=False
    def stop(signum,frame):
        nonlocal stopped
        stopped=True
    previous={n:signal.signal(n,stop) for n in (signal.SIGINT,signal.SIGTERM)}
    try:
        with usb_lease(args.device_lock) as lease:
            require_paused(args.address)
            from driver_reimplementation.device_linux import DeviceLibrary,DeviceBackend
            library=DeviceLibrary(args.library.resolve(strict=True),args.library_sha256)
            result=run(args.output,lambda channel:DeviceBackend(library,args.address,channel),
                       stop=lambda:stopped,begin=lambda:lease.begin('management'),**selection)
            if result['usb_settled']:
                lease.settle()
    finally:
        for number,handler in previous.items():signal.signal(number,handler)
    print(json.dumps(result,sort_keys=True),flush=True)
    return 0 if result['result']=='management-complete-and-closed' else 2


if __name__=='__main__':raise SystemExit(main())
