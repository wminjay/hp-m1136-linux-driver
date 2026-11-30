# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed read-only status producer for the future first-page window broker.

In a privileged run all project modules must be supplied as pinned in-memory
sources, never imported from a user-writable tree. No print/scan submission,
service control, credentials, spool access, USB or caller-selected URL exists.
Only aggregates leave; transient IPP/XML entities are not serialized.
The legacy listener is selected from the verified daemon's IPv4 sockets.
Sites with multiple LAN listeners can set a single IPv4 address in the
administrator-owned /etc/m1136-independent/legacy-scanner-address file.
"""
from contextlib import ExitStack
import json
from ipaddress import IPv4Address
import os
import re
import socket
import stat
import struct
import subprocess

from tools import print_cups_policy_metadata as metadata
from driver_reimplementation import print_maintenance_http as http
from driver_reimplementation import print_maintenance_ipp as ipp
from driver_reimplementation.print_maintenance_scanner import reduce_scanner_status

SCHEDULER='0c2b45ff860b04ded285eb60b78a02635cffe737811055653a505e0740393168'
SCANNER_PORT=8090
SCANNER_ADDRESS_FILE='/etc/m1136-independent/legacy-scanner-address'
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','SYSTEMD_COLORS':'0'}


class StatusFault(ValueError):
    pass


def need(value,why):
    if not value:raise StatusFault(why)


def command(args,maximum):
    result=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          close_fds=True,cwd='/',env=ENV)
    need(result.returncode==0 and not result.stderr and 0<len(result.stdout)<=maximum,'status metadata command')
    return result.stdout


def service(name, *, inactive=False):
    need(name in ('cups.service','airsaned.service'),'fixed service')
    need(not inactive or name=='airsaned.service','fixed inactive scanner')
    fields=('Id','LoadState','ActiveState','SubState','MainPID','InvocationID')
    raw=command(('/usr/bin/systemctl','show','--no-pager','--all','--property='+','.join(fields),name),4096)
    row={}
    for line in raw.decode('ascii').splitlines():
        key,sep,value=line.partition('=');need(sep and key in fields and key not in row,'service row');row[key]=value
    need(set(row)==set(fields) and row['Id']==name and row['LoadState']=='loaded','fixed service metadata')
    if inactive:
        need(row['ActiveState']=='inactive' and row['SubState']=='dead' and row['MainPID']=='0',
             'legacy scanner is not inactive')
        return None
    need(row['ActiveState']=='active' and
         row['SubState']=='running' and re.fullmatch('[1-9][0-9]{0,9}',row['MainPID']) and
         re.fullmatch('[0-9a-f]{32}',row['InvocationID']),'existing service not running')
    pid=int(row['MainPID'])
    with open('/proc/%d/stat'%pid,'rb') as stream:data=stream.read(4097)
    split=data.rfind(b') ');tokens=data[split+2:].split()
    need(data.startswith(str(pid).encode()+b' (') and split>0 and len(tokens)==50 and tokens[19].isdigit(),'service lifetime')
    need(os.path.samestat(os.stat('/proc/self/ns/net'),os.stat('/proc/%d/ns/net'%pid)),'service network namespace')
    return (pid,int(tokens[19]),row['InvocationID'])


def configuration_matches(first,second):
    need(first['scheduler_sha256']==second['scheduler_sha256']==SCHEDULER and
         first['package_version']==second['package_version']=='2.4.2-3+deb12u9' and
         first['configuration_files']==second['configuration_files'] and
         first['current_service_pid']==second['current_service_pid'] and
         first['current_service_invocation']==second['current_service_invocation'] and
         all(value['scheduler_matches_local_package_manifest'] is True and value['configuration_predates_current_process'] is True and
             value['service_environment_arrays_verified_empty'] is True and value['policy']['profile']=='fixed-default-policy-job-state-visible'
             for value in (first,second)),'unqualified or changed scheduler/policy')


def qualified_queue(queue,profile):
    need(type(queue) is dict and type(profile) is dict and
         all(type(queue.get(k)) is int and 0<=queue[k]<=512 for k in ('server_nonterminal_groups','nonterminal_groups_observed','destinations_before','classes_before')) and
         all(type(profile.get(k)) is int and 0<=profile[k]<=32 for k in ('declared_printers','declared_classes')) and
         queue.get('classification')=='no-work-reported-in-visible-scope' and
         queue.get('complete_visible_exchange_set') is True and queue.get('server_nonterminal_groups')==0 and
         queue.get('nonterminal_groups_observed')==0 and queue.get('destinations_before')==profile['declared_printers']+profile['declared_classes'] and
         queue.get('classes_before')==profile['declared_classes'],'queue reports work, incomplete scope or destination mismatch')
    # The installed source's get_jobs implementation was compared byte-for-byte
    # with upstream 2.4.2: my-jobs=false leaves the username filter empty. The
    # fixed policy above does not redact the sole requested job-state field.
    # This is coverage of the trusted scheduler's valid active-job list, not
    # forensic proof about malformed spool state or continuous device idleness.
    return 'pinned-cups-2.4.2-valid-active-job-list'


def cups_exchange(query,anchor,counts):
    need(type(query) is ipp.Query and len(query.body)<=2048 and query.body[:4] in (b'\x02\x00\x40\x02',b'\x02\x00\x00\x0a') and
         (query.resource=='/' or re.fullmatch(r'/(printers|classes)/[A-Za-z0-9][A-Za-z0-9_.-]{0,126}',query.resource)),'fixed IPP status operation')
    need(service('cups.service')==anchor,'CUPS changed before query')
    parent=os.lstat('/run/cups');before=os.lstat('/run/cups/cups.sock')
    need(stat.S_ISDIR(parent.st_mode) and parent.st_uid==0 and not parent.st_mode&0o022 and
         stat.S_ISSOCK(before.st_mode) and before.st_uid==0,'root-owned CUPS domain endpoint')
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as stream:
        stream.settimeout(5);stream.connect('/run/cups/cups.sock')
        peer,uid,gid=struct.unpack('3i',stream.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        need(uid==0 and 0<=gid<2**31 and peer in (1,anchor[0]) and os.path.samestat(before,os.lstat('/run/cups/cups.sock')) and
             service('cups.service')==anchor,'CUPS peer identity')
        header=(b'POST '+query.resource.encode()+b' HTTP/1.1\r\nHost: localhost:631\r\nContent-Type: application/ipp\r\n'
                b'Accept: application/ipp\r\nConnection: close\r\nContent-Length: '+str(len(query.body)).encode()+b'\r\n\r\n')
        stream.sendall(header+query.body)
        response=http._receive(stream.recv,b'application/ipp')
    need(service('cups.service')==anchor and os.path.samestat(before,os.lstat('/run/cups/cups.sock')),'CUPS changed after query')
    counts['cups_queries']+=1
    return ipp.Exchange(query,200,'application/ipp',response)


def scanner_tcp_rows():
    with open('/proc/self/net/tcp','rb') as table:
        raw=table.read(524289)
    need(len(raw)<=524288,'TCP table bound')
    rows=[line.split() for line in raw.splitlines()[1:]]
    need(all(len(row)>=10 for row in rows),'TCP table row')
    return rows


def owned_scanner_sockets(pid,inodes):
    owned=set()
    links={f'socket:[{inode}]':inode for inode in inodes}
    if not links:return owned
    with os.scandir('/proc/%d/fd'%pid) as fds:
        for index,entry in enumerate(fds):
            need(index<4096,'scanner fd bound')
            try:
                inode=links.get(os.readlink(entry.path))
                if inode is not None:
                    info=entry.stat()
                    if stat.S_ISSOCK(info.st_mode) and info.st_ino==inode:
                        owned.add(inode)
                        if len(owned)==len(links):break
            except FileNotFoundError:
                # Other scanner connections can close during the descriptor walk.
                continue
    return owned


def configured_scanner_address():
    directory,name=os.path.split(SCANNER_ADDRESS_FILE)
    with ExitStack() as stack:
        try:
            parent=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
            stack.callback(os.close,parent)
            info=os.fstat(parent)
            need(info.st_uid==0 and not info.st_mode&0o022,'administrator-owned scanner address directory')
            fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=parent)
            stack.callback(os.close,fd)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise StatusFault('cannot open legacy scanner address') from exc
        before=os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_uid==0 and not before.st_mode&0o022 and
             before.st_nlink==1 and 7<=before.st_size<=16,'administrator-owned scanner address file')
        data=os.pread(fd,17,0);after=os.fstat(fd)
        need(len(data)==before.st_size and before.st_size==after.st_size and
             before.st_mtime_ns==after.st_mtime_ns and before.st_ctime_ns==after.st_ctime_ns,
             'scanner address changed while reading')
        need(re.fullmatch(rb'[0-9.]{7,15}\n?',data),'expected a single IPv4 scanner address')
        return data.removesuffix(b'\n').decode('ascii')


def scanner_listener(pid,*,configured_address=None):
    listeners={}
    port=b':%04X'%SCANNER_PORT
    for row in scanner_tcp_rows():
        if row[3]==b'0A' and row[1].endswith(port):
            address=row[1][:-len(port)]
            need(re.fullmatch(b'[0-9A-F]{8}',address) and row[9].isdigit() and int(row[9])>0,
                 'scanner listener identity')
            listeners[int(row[9])]=IPv4Address(struct.pack('<I',int(address,16)))
    candidates={listeners[inode] for inode in owned_scanner_sockets(pid,listeners)}
    if configured_address is not None:
        need(type(configured_address) is str,'expected a concrete IPv4 scanner address')
        try:
            address=IPv4Address(configured_address)
        except ValueError as exc:
            raise StatusFault('expected a concrete IPv4 scanner address') from exc
        need(not address.is_unspecified and not address.is_multicast and
             (address in candidates or any(item.is_unspecified for item in candidates)),
             'scanner does not own a listener for the configured address')
        return str(address)
    # With an interface-bound AirSane service this is its configured LAN address.
    concrete={item for item in candidates if not item.is_loopback and not item.is_unspecified}
    if not concrete:
        concrete={item for item in candidates if item.is_loopback}
        if not concrete and any(item.is_unspecified for item in candidates):
            concrete={IPv4Address('127.0.0.1')}
    need(len(concrete)==1,'missing or ambiguous IPv4 scanner listener')
    return str(concrete.pop())


def scanner_status(anchor,counts):
    need(service('airsaned.service')==anchor,'scanner changed before query')
    host=scanner_listener(anchor[0],configured_address=configured_scanner_address())
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as stream:
        stream.settimeout(5);stream.bind((host,0));source=stream.getsockname()
        need(stream.getsockopt(socket.SOL_SOCKET,socket.SO_MARK)==0 and
             not stream.getsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,16),'default local scanner socket')
        def route():
            raw=command(('/usr/sbin/ip','-j','-4','route','get',host,'from',host,'ipproto','tcp','sport',str(source[1]),
                         'dport',str(SCANNER_PORT),'uid','0'),4096)
            rows=json.loads(raw)
            need(type(rows) is list and len(rows)==1 and all(rows[0].get(k)==v for k,v in
                 {'type':'local','dev':'lo','dst':host,'from':host}.items()) and
                 not set(rows[0])&{'gateway','via','encap','nhid','nexthops'},'scanner route is not explicit same-host local')
        route();stream.connect((host,SCANNER_PORT));need(stream.getpeername()==(host,SCANNER_PORT) and stream.getsockname()==source,'scanner tuple')
        address='%08X'%struct.unpack('<I',socket.inet_aton(host))[0]
        local=('%s:%04X'%(address,SCANNER_PORT)).encode();remote=('%s:%04X'%(address,source[1])).encode()
        accepted=False
        for _ in range(32):
            matches=[]
            for fields in scanner_tcp_rows():
                if (fields[1],fields[2],fields[3])==(local,remote,b'01'):
                    need(fields[9].isdigit() and int(fields[9])>0,'scanner accepted socket inode');matches.append(int(fields[9]))
            need(len(matches)<=1,'ambiguous scanner tuple')
            if not matches:continue
            accepted=bool(owned_scanner_sockets(anchor[0],matches))
            if accepted:break
        need(accepted and service('airsaned.service')==anchor,'scanner did not accept the verified peer')
        route()
        stream.sendall(f'GET /eSCL/ScannerStatus HTTP/1.1\r\nHost: {host}:{SCANNER_PORT}\r\n'
                       'Accept: text/xml\r\nConnection: close\r\n\r\n'.encode('ascii'))
        body=http._receive(stream.recv,b'text/xml');result=reduce_scanner_status(body);del body
        counts['scanner_queries']+=1;route()
    need(service('airsaned.service')==anchor,'scanner changed after query')
    return result


def socket_activation(raw):
    values={}
    for line in raw.decode('ascii').splitlines():
        key,sep,value=line.partition('=')
        need(sep and key not in values,'ambiguous domain socket activation')
        values[key]=value
    need(values=={'Id':'cups.socket','LoadState':'loaded','ActiveState':'active',
                  'Listen':'/run/cups/cups.sock (Stream)','Triggers':'cups.service'},'fixed domain socket activation')


def survey(*, scanner_inactive=False):
    need(os.getuid()==os.geteuid()==0,'fixed root status producer')
    first=metadata.inspect();configuration_matches(first,first)
    activation=command(('/usr/bin/systemctl','show','--no-pager','--all','--property=Id,LoadState,ActiveState,Listen,Triggers','cups.socket'),4096)
    socket_activation(activation)
    cups=service('cups.service');scanner=service('airsaned.service',inactive=scanner_inactive)
    need((cups[0],cups[2])==(first['current_service_pid'],first['current_service_invocation']),'CUPS metadata lifetime')
    counts=dict(cups_queries=0,scanner_queries=0)
    a=cups_exchange(ipp.inventory_request(),cups,counts)
    jobs=tuple(cups_exchange(query,cups,counts) for query in ipp.job_requests(a))
    server=cups_exchange(ipp.server_jobs_request(),cups,counts)
    b=cups_exchange(ipp.inventory_request(after=True),cups,counts)
    queue=ipp.reduce_queue_status(a,jobs,b,server)
    coverage=qualified_queue(queue,first['policy'])
    if scanner is None:
        scan=dict(classification='legacy-scanner-service-inactive')
    else:
        scan=scanner_status(scanner,counts)
        need(scan['classification']=='reported-idle-no-nonterminal-jobs' and scan['nonterminal_jobs']==0,'scanner reports busy or unknown')
    second=metadata.inspect();configuration_matches(first,second)
    need(service('cups.service')==cups and service('airsaned.service',inactive=scanner_inactive)==scanner,'service lifetime changed')
    return dict(schema='m1136-fixed-first-page-live-status-v1',queue=queue,queue_coverage=coverage,scanner=scan,
                counts=counts,cups_pid=cups[0],scanner_pid=None if scanner is None else scanner[0],
                policy_sha256=first['configuration_files']['/etc/cups/cupsd.conf']['sha256'],
                scheduler_sha256=SCHEDULER,metadata_bookends_match=True,continuous_idle_proven=False,
                new_submissions_inhibited=False,services_modified=False,submit_permitted=False)
