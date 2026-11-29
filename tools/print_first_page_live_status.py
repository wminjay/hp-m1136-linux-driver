# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed read-only status producer for the future first-page window broker.

In a privileged run all project modules must be supplied as pinned in-memory
sources, never imported from a user-writable tree. No print/scan submission,
service control, credentials, spool access, USB or caller-selected URL exists.
Only aggregates leave; transient IPP/XML entities are not serialized.
"""
import json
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
HOST='192.168.100.30'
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


def scanner_status(anchor,counts):
    need(service('airsaned.service')==anchor,'scanner changed before query')
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as stream:
        stream.settimeout(5);stream.bind((HOST,0));source=stream.getsockname()
        need(stream.getsockopt(socket.SOL_SOCKET,socket.SO_MARK)==0 and
             not stream.getsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,16),'default local scanner socket')
        def route():
            raw=command(('/usr/sbin/ip','-j','-4','route','get',HOST,'from',HOST,'ipproto','tcp','sport',str(source[1]),
                         'dport','8090','uid','0'),4096)
            rows=json.loads(raw)
            need(type(rows) is list and len(rows)==1 and all(rows[0].get(k)==v for k,v in
                 {'type':'local','dev':'lo','dst':HOST,'from':HOST}.items()) and
                 not set(rows[0])&{'gateway','via','encap','nhid','nexthops'},'scanner route is not explicit same-host local')
        route();stream.connect((HOST,8090));need(stream.getpeername()==(HOST,8090) and stream.getsockname()==source,'scanner tuple')
        address='%08X'%struct.unpack('<I',socket.inet_aton(HOST))[0]
        local=('%s:%04X'%(address,8090)).encode();remote=('%s:%04X'%(address,source[1])).encode()
        accepted=False
        for _ in range(32):
            with open('/proc/self/net/tcp','rb') as table:raw=table.read(524289)
            need(len(raw)<=524288,'TCP table bound')
            matches=[]
            for line in raw.splitlines()[1:]:
                fields=line.split();need(len(fields)>=10,'TCP table row')
                if (fields[1],fields[2],fields[3])==(local,remote,b'01'):
                    need(fields[9].isdigit() and int(fields[9])>0,'scanner accepted socket inode');matches.append(int(fields[9]))
            need(len(matches)<=1,'ambiguous scanner tuple')
            if not matches:continue
            with os.scandir('/proc/%d/fd'%anchor[0]) as fds:
                for index,entry in enumerate(fds):
                    need(index<4096,'scanner fd bound')
                    s=entry.stat()
                    if stat.S_ISSOCK(s.st_mode) and s.st_ino==matches[0] and os.readlink(entry.path)=='socket:[%d]'%matches[0]:
                        accepted=True;break
            if accepted:break
        need(accepted and service('airsaned.service')==anchor,'scanner did not accept the verified peer')
        route()
        stream.sendall(b'GET /eSCL/ScannerStatus HTTP/1.1\r\nHost: 192.168.100.30:8090\r\nAccept: text/xml\r\nConnection: close\r\n\r\n')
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
