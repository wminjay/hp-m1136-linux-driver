# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed passive maintenance survey. No service endpoints or USB device opens.
Only existing systemd manager metadata, kernel socket tables, cached attributes,
node metadata and bounded proc fd-link comparison. No remote output files.
"""
import datetime
import json
import os
from pathlib import Path
import re
import resource
import stat
import struct
import subprocess
import sys

SCHEMA = 'm1136-passive-maintenance-v1'
UNITS = ('cups.service', 'cups.socket', 'cups.path', 'airsaned.service')
PATTERNS = ('*cups*', '*airsane*', 'ipp-usb*', 'saned*', 'printer.target', 'hplip*')
PROPS = ('Id','LoadState','ActiveState','SubState','UnitFileState','MainPID','Restart',
         'TriggeredBy','Triggers','PartOf','WantedBy','RequiredBy','OnFailure','Listen','Paths','InvocationID')
CTL = '/usr/bin/systemctl'
SHOW = (CTL,'show','--no-pager','--all','--property='+','.join(PROPS),*UNITS)
UNITS_CMD = (CTL,'list-units','--all','--no-pager','--no-legend','--plain','--full',*PATTERNS)
FILES_CMD = (CTL,'list-unit-files','--no-pager','--no-legend','--full',*PATTERNS)
SYS = Path('/sys/bus/usb/devices/1-1.3'); NODE = '/dev/bus/usb/001/007'
ATTR = {'idVendor':'03f0','idProduct':'042a','serial':'000000000QHDAGR6PR1a','busnum':'1','devnum':'7','devpath':'1.3','bConfigurationValue':'1','bNumInterfaces':'3'}
PORTS = {631:'ipp',8090:'escl',6566:'saned'}
MAX_PIDS=512; MAX_FDS=4096; MAX_TOTAL=32768

class Incomplete(ValueError):pass

def check(ok,msg):
    if not ok:raise Incomplete(msg)

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def attempt(fn,*args):
    try:return {'ok':True,'value':fn(*args)}
    except (OSError,ValueError) as e:
        # Never export arbitrary paths, command stderr, addresses or fd targets.
        return {'ok':False,'error':type(e).__name__,'errno':getattr(e,'errno',None),'reason':str(e) if type(e) is Incomplete else None}

def read_fixed(path,maximum):
    with path.open('rb') as f:data=f.read(maximum+1)
    check(len(data)<=maximum,'file-bound');return data

def command(argv):
    check(argv in (SHOW,UNITS_CMD,FILES_CMD),'command-not-in-profile')
    p=subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd='/',
                     env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','SYSTEMD_COLORS':'0','SYSTEMD_PAGER':''},close_fds=True)
    # Bounds apply to parsing/readback, not systemctl itself or wall-clock time.
    check(p.returncode==0 and not p.stderr and len(p.stdout)<=65536,'manager-query-incomplete')
    return p.stdout.decode('ascii')

def parse_show(text):
    result={}
    for block in text.strip('\n').split('\n\n'):
        fields={}
        for line in block.splitlines():
            k,sep,v=line.partition('=');check(sep and k in PROPS and k not in fields and len(v)<=2048,'manager-properties')
            fields[k]=v
        check(all(fields.get(k) for k in ('Id','LoadState','ActiveState','SubState')),'missing-unit-state')
        unit=fields['Id'];check(unit in UNITS and unit not in result,'unexpected-unit')
        # Only return explicitly requested system-manager fields of four known units.
        result[unit]=fields
    check(set(result)==set(UNITS),'unit-coverage');return result

def parse_names(text):
    names=[]
    for line in text.splitlines():
        cols=line.split()
        if not cols:continue
        n=cols[0];check(re.fullmatch(r'[A-Za-z0-9_.@:\\-]{1,192}',n) and n not in names and len(names)<96,'inventory-name')
        names.append(n)
    return sorted(names)

def target():
    matched={k:read_fixed(SYS/k,128).strip()==v.encode('ascii') for k,v in ATTR.items()}
    # Do not follow a device that moved or search the bus for substitutes.
    check(all(matched.values()),'cached-target-mismatch')
    s=os.lstat(NODE);check(stat.S_ISCHR(s.st_mode) and (os.major(s.st_rdev),os.minor(s.st_rdev))==(189,6),'target-node-mismatch')
    drivers=[]
    for i in range(3):
        d=SYS.parent/(SYS.name+':1.'+str(i));n=read_fixed(d/'bInterfaceNumber',16).strip();check(n==f'{i:02x}'.encode(),'interface-number')
        try:name=Path(os.readlink(d/'driver')).name
        except FileNotFoundError:name=None
        check(name is None or re.fullmatch(r'[A-Za-z0-9_-]{1,64}',name),'interface-driver')
        # Distinguish absent binding from vanished interface on a single sample.
        check(read_fixed(d/'bInterfaceNumber',16).strip()==n,'interface-changed');drivers.append(name)
    return dict(fixed_identity_matches=True,node=NODE,node_dev=s.st_dev,node_inode=s.st_ino,rdev=[189,6],interface_drivers=drivers)

def tcp_counts(raw):
    lines=raw.splitlines();check(lines and b'local_address' in lines[0] and len(lines)<=4097,'tcp-table')
    counts={v:{'listen':0,'established':0,'other':0} for v in PORTS.values()}
    for line in lines[1:]:
        fields=line.split();check(len(fields)>=10 and re.fullmatch(rb'(?:[0-9A-F]{8}|[0-9A-F]{32}):[0-9A-F]{4}',fields[1]) and re.fullmatch(rb'[0-9A-F]{2}',fields[3]),'tcp-row')
        label=PORTS.get(int(fields[1][-4:],16))
        if label:counts[label][{b'0A':'listen',b'01':'established'}.get(fields[3],'other')]+=1
    return counts

def sockets():
    s=os.lstat('/run/cups/cups.sock')
    return dict(cups_socket_node=stat.S_ISSOCK(s.st_mode),socket_inode=s.st_ino,
                tcp4=tcp_counts(read_fixed(Path('/proc/net/tcp'),262144)),tcp6=tcp_counts(read_fixed(Path('/proc/net/tcp6'),262144)))

def holders():
    h=dict(pid_dirs=0,fd_dirs_listed=0,fd_dirs_denied=0,fd_dirs_other_errors=0,links_examined=0,link_denied=0,link_other_errors=0,target_links=0,capped=False)
    with os.scandir('/proc') as procs:
        for entry in procs:
            if not re.fullmatch(r'[0-9]+',entry.name):continue
            if h['pid_dirs']>=MAX_PIDS or h['links_examined']>=MAX_TOTAL:h['capped']=True;break
            h['pid_dirs']+=1
            try:
                with os.scandir('/proc/'+entry.name+'/fd') as fds:
                    for i,fd in enumerate(fds):
                        if i>=MAX_FDS or h['links_examined']>=MAX_TOTAL:h['capped']=True;break
                        check(re.fullmatch(r'[0-9]+',fd.name),'fd-entry');h['links_examined']+=1
                        try:dest=os.readlink(fd.path)
                        except PermissionError:h['link_denied']+=1;continue
                        except OSError:h['link_other_errors']+=1;continue
                        if dest.removesuffix(' (deleted)')==NODE:h['target_links']+=1
                    h['fd_dirs_listed']+=1
            except PermissionError:h['fd_dirs_denied']+=1
            except OSError:h['fd_dirs_other_errors']+=1
    return h

def survey():
    return dict(utc=now(),units=attempt(lambda:parse_show(command(SHOW))),loaded_names=attempt(lambda:parse_names(command(UNITS_CMD))),
                installed_names=attempt(lambda:parse_names(command(FILES_CMD))),target=attempt(target),sockets=attempt(sockets))

def main():
    u=os.uname();check((u.sysname,u.nodename,u.release,u.machine,os.geteuid(),struct.calcsize('P'))==('Linux','printpi','6.12.109+rpt-rpi-v6','armv6l',1000,4),'host-profile')
    check(sys.version_info[:3]==(3,11,2) and sys.flags.no_site and sys.flags.isolated and sys.dont_write_bytecode,'python-profile')
    resource.setrlimit(resource.RLIMIT_CORE,(0,0));before=survey();fds=attempt(holders) if before['target']['ok'] else {'ok':False,'reason':'target-not-matched'};after=survey()
    print(json.dumps(dict(schema=SCHEMA,host=u.nodename,uid=os.geteuid(),before=before,visible_holders=fds,after=after,
          ipp_jobs_queried=False,escl_status_queried=False,device_opened=False,services_modified=False),sort_keys=True),flush=True)
    return 0  # Receipt of survey; NOT authorization, nor proof that every field was available.
if __name__=='__main__':raise SystemExit(main())
