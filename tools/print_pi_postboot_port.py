# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordinary-user, fixed-port re-observation after a Pi boot. No USB open.

This only identifies a candidate for later *metadata* comparisons. It does not
update a backend plan, discover substitute devices, or authorize a connection.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import stat
import struct
import sys

PORT = Path('/sys/bus/usb/devices/1-1.3')
BOOT = Path('/proc/sys/kernel/random/boot_id')
MATCH = {'idVendor':b'03f0', 'idProduct':b'042a', 'serial':b'000000000QHDAGR6PR1a',
         'busnum':b'1', 'devpath':b'1.3', 'bConfigurationValue':b'1', 'bNumInterfaces':b'3'}
DESCRIPTORS = 'e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20'


class Incomplete(ValueError):
    pass


def need(test, code):
    if not test:
        raise Incomplete(code)


def read(path, maximum):
    with path.open('rb') as f:
        data = f.read(maximum+1)
    need(len(data)<=maximum, 'attribute-too-large')
    return data


def boot_tag():
    token = read(BOOT, 37).strip()
    need(re.fullmatch(rb'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}',token), 'boot-id-format')
    return hashlib.sha256(token).hexdigest()


def observation():
    boot = boot_tag()
    # stat the current sysfs directory itself; only kernel-cached leaves are read.
    port = PORT.stat()
    need(stat.S_ISDIR(port.st_mode), 'port-not-directory')
    for key, expected in MATCH.items():
        need(read(PORT/key, 128).strip()==expected, 'fixed-port-identity-mismatch')
    raw = read(PORT/'descriptors', 103)
    need(len(raw)==103 and hashlib.sha256(raw).hexdigest()==DESCRIPTORS, 'cached-descriptors-changed')
    value = read(PORT/'devnum', 16).strip()
    need(re.fullmatch(rb'[1-9][0-9]{0,2}', value) and int(value)<=127, 'invalid-address')
    address = int(value)
    # Fixed bus 1: Linux usbfs minor = (bus-1)*128 + address-1. No
    # access to the old /007 path if it is no longer the observed address.
    rdev = (189, address-1)
    need(read(PORT/'dev', 32).strip()==f'{rdev[0]}:{rdev[1]}'.encode(), 'sysfs-dev-mismatch')
    node_name = f'/dev/bus/usb/001/{address:03d}'
    node = os.lstat(node_name)
    need(stat.S_ISCHR(node.st_mode) and (os.major(node.st_rdev),os.minor(node.st_rdev))==rdev, 'node-mismatch')
    return dict(boot_tag=boot, port_dev=port.st_dev, port_inode=port.st_ino, descriptor_hash=DESCRIPTORS,
                bus=1, address=address, node=node_name, major=rdev[0], minor=rdev[1], node_dev=node.st_dev,
                node_inode=node.st_ino, node_ctime_ns=node.st_ctime_ns)


def inspect():
    phase = 'before'
    result = dict(schema='m1136-postboot-fixed-port-v1',candidate=None,reason=None,
                  old_address_matches=None,submit_permitted=False)
    try:
        first = observation()
        phase = 'after'
        second = observation()
        need(first==second, 'observations-differ')
        result.update(candidate=second, old_address_matches=second['address']==7)
    except Incomplete as e:
        result['reason'] = phase+':'+str(e)
    except OSError as e:
        result['reason'] = phase+':os-error-'+str(e.errno)
    return result


def main():
    u=os.uname()
    need((u.sysname,u.nodename,u.release,u.machine,os.geteuid(),struct.calcsize('P'))==
         ('Linux','printpi','6.12.109+rpt-rpi-v6','armv6l',1000,4), 'wrong-platform')
    need(sys.version_info[:3]==(3,11,2) and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode, 'python-profile')
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    summary=inspect()
    print(json.dumps(summary,sort_keys=True),flush=True)
    return 0 if summary['candidate'] is not None else 2


if __name__=='__main__':
    raise SystemExit(main())
