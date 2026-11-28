# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed ordinary-user probe: classify existing local TCP listeners. No connect.

Only the two selected daemon PIDs from the manager and PID 1 for fd-link
comparison. Never open a proc fd target. Keep raw manager data, inode numbers,
addresses, fd names and unrelated link targets off stdout. No remote files.
"""
import datetime
import json
import os
from pathlib import Path
import re
import resource
import struct
import subprocess
import sys

UNITS = ('cups.service', 'airsaned.service', 'cups.socket', 'cups.path')
PROPS = ('Id', 'LoadState', 'ActiveState', 'SubState', 'MainPID', 'Listen', 'Triggers', 'InvocationID')
SHOW = ('/usr/bin/systemctl', 'show', '--no-pager', '--all', '--property='+','.join(PROPS), *UNITS)
PORTS = {631:'ipp', 8090:'escl'}
FAMILIES = ('tcp', 'tcp6')
MAX_FDS = 1024


class Incomplete(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Incomplete(reason)


def small(path, limit):
    with Path(path).open('rb') as f:
        data = f.read(limit+1)
    require(len(data) <= limit, 'input-bound')
    return data


def parse_units(data):
    units = {}
    for block in data.decode('ascii').rstrip('\n').split('\n\n'):
        fields = {}
        for line in block.splitlines():
            key, sep, value = line.partition('=')
            require(sep and key in PROPS and key not in fields and len(value)<=2048, 'manager-field')
            fields[key] = value
        name = fields.get('Id')
        require(name in UNITS and name not in units and fields.get('LoadState')=='loaded' and
                fields.get('ActiveState')=='active' and fields.get('SubState')=='running' and
                re.fullmatch(r'[0-9a-f]{32}', fields.get('InvocationID','')), 'unit-not-in-expected-state')
        if name.endswith('.service'):
            require(re.fullmatch(r'[1-9][0-9]{0,7}', fields.get('MainPID','')) and int(fields['MainPID'])>1, 'service-pid')
        units[name] = fields
    require(set(units)==set(UNITS) and units[UNITS[0]]['MainPID']!=units[UNITS[1]]['MainPID'], 'manager-coverage')
    return units


def units_now():
    p = subprocess.run(SHOW, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       cwd='/', close_fds=True, env={'PATH':'/usr/bin:/bin','LC_ALL':'C','SYSTEMD_COLORS':'0'})
    require(p.returncode==0 and not p.stderr and len(p.stdout)<=16384, 'manager-query')
    return parse_units(p.stdout)


def listeners(data, family):
    # Linux prints each address as host-endian 32-bit words; fixed little-endian ARM.
    width = {'tcp':8, 'tcp6':32}[family]
    loop = {'tcp':b'0100007F', 'tcp6':b'0'*24+b'01000000'}[family]
    lines = data.splitlines()
    require(0<len(lines)<=4097 and b'local_address' in lines[0] and b'inode' in lines[0], 'tcp-table')
    found = []
    for line in lines[1:]:
        fields = line.split()
        require(len(fields)>=10 and re.fullmatch(rb'[0-9A-F]{%d}:[0-9A-F]{4}'%width,fields[1]) and
                re.fullmatch(rb'[0-9A-F]{2}',fields[3]), 'tcp-row')
        addr, port = fields[1].split(b':')
        label = PORTS.get(int(port,16))
        if label is None or fields[3]!=b'0A':
            continue
        require(re.fullmatch(rb'[1-9][0-9]{0,19}', fields[9]) and len(found)<32, 'listener-inode-or-bound')
        kind = 'loopback' if addr==loop else ('wildcard' if addr==b'0'*width else 'other')
        found.append((family,label,kind,addr,int(fields[9])))
    return found


def start_ticks(pid):
    raw = small('/proc/'+pid+'/stat',4096)
    prefix, sep, fields = raw.rpartition(b') ')
    rest = fields.split()
    require(sep and prefix.startswith(pid.encode()+b' (') and len(rest)>=20 and
            re.fullmatch(rb'[1-9][0-9]{0,19}',rest[19]), 'process-stat')
    return int(rest[19])


def netns(pid):
    value = os.readlink('/proc/'+pid+'/ns/net')
    require(re.fullmatch(r'net:\[[0-9]+\]',value), 'net-namespace')
    return value


def reference(pid, ids):
    seen = set()
    with os.scandir('/proc/'+pid+'/fd') as entries:
        for i, entry in enumerate(entries):
            require(i<MAX_FDS and re.fullmatch(r'[0-9]{1,10}',entry.name), 'fd-bound')
            text = os.readlink(entry.path)
            m = re.fullmatch(r'socket:\[([1-9][0-9]{0,19})\]',text)
            if m and int(m[1]) in ids:
                seen.add(int(m[1]))
    return seen


def checked(fn, *args):
    try:
        return 'sampled',fn(*args)
    except PermissionError:
        return 'denied',None
    except (OSError, ValueError) as exc:
        return (str(exc) if type(exc) is Incomplete else 'unavailable'),None


def sample():
    units = units_now()
    rows = sorted(r for family in FAMILIES for r in listeners(small('/proc/self/net/'+family,524288),family))
    ids = {r[-1] for r in rows}
    require(len(ids)==len(rows),'ambiguous-listener-inodes')
    own_ns = netns('self')
    refs = {}; tokens = []
    for role,pid in (('manager','1'),('cups',units[UNITS[0]]['MainPID']),('airsane',units[UNITS[1]]['MainPID'])):
        # Bind the sampled links to two readable start times, not just a numeric PID.
        s1,t1 = checked(start_ticks,pid)
        ns,n = checked(netns,pid)
        f, matches = checked(reference,pid,ids) if s1=='sampled' else ('not-sampled',None)
        s2,t2 = checked(start_ticks,pid)
        stable = s1==s2=='sampled' and t1==t2
        counts = None
        if stable and matches is not None:
            counts = {key:sum(r[1]==key and r[-1] in matches for r in rows) for key in PORTS.values()}
        refs[role] = dict(pid_lifetime_sample_matches=stable, namespace_read=ns,
                          same_net_namespace=(n==own_ns if n is not None and stable else None),
                          fd_read=f, matched_listener_counts=counts)
        tokens.append((pid,t1,t2,n,matches))
    classes = {f:{p:{k:sum(r[:3]==(f,p,k) for r in rows) for k in ('loopback','wildcard','other')}
                  for p in PORTS.values()} for f in FAMILIES}
    # No list of other installed socket units means 'only this configured unit', not 'only activator'.
    activators = dict(known_cups_socket_is_fixed_unix_only=units['cups.socket'].get('Listen')=='/run/cups/cups.sock (Stream)',
                      cups_socket_triggers_cups='cups.service' in units['cups.socket'].get('Triggers','').split(),
                      cups_path_triggers_cups='cups.service' in units['cups.path'].get('Triggers','').split())
    report = dict(listeners=classes,selected_holders=refs,activation=activators)
    return report,(units,own_ns,rows,tokens)


def main():
    u=os.uname()
    require((u.sysname,u.nodename,u.release,u.machine,os.geteuid(),sys.byteorder,struct.calcsize('P'))==
            ('Linux','printpi','6.12.109+rpt-rpi-v6','armv6l',1000,'little',4),'host-profile')
    require(sys.version_info[:3]==(3,11,2) and sys.flags.no_site and sys.flags.isolated and sys.dont_write_bytecode,'python-profile')
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
    t=utc();a,x=checked(sample);b,y=checked(sample) if a=='sampled' else ('not-sampled',None)
    result=dict(schema='m1136-passive-listeners-v1',begin=t,end=utc(),sample_status=[a,b],
                samples=[v[0] if v is not None else None for v in (x,y)],
                selected_samples_match=(x==y if x is not None and y is not None else None),
                exclusive_listener_ownership='unverified',status_connection_attempted=False)
    print(json.dumps(result,sort_keys=True),flush=True)
    return 0 if a==b=='sampled' else 2


if __name__=='__main__':
    raise SystemExit(main())
