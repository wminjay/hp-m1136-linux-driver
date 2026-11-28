# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only fixed CUPS policy metadata; no service/client/device operations.

Stdlib-only sealed-source root diagnostic. Configuration bodies, queue names,
URIs, accounts and credentials never leave this collector. No spool files or
certificate are read. Metadata qualification alone is not a job/idle verdict.
"""
import hashlib
import json
import os
import re
import stat
import subprocess
import time


class PolicyFault(ValueError):
    pass


def need(value, why):
    if not value:
        raise PolicyFault(why)


def sections(raw):
    need(type(raw) is bytes and len(raw)<=65536 and b'\0' not in raw,'configuration byte bound')
    text=raw.decode('utf-8')
    roots=[]; stack=[]
    for line in text.splitlines():
        need(len(line)<=4096,'configuration line bound')
        line=line.strip()
        if not line or line.startswith('#'):continue
        if line.startswith('<'):
            match=re.fullmatch(r'<(/?)([A-Za-z]+)(?:\s+([^<>]+))?>',line)
            need(match is not None,'configuration section grammar')
            close,name,args=match.groups();name=name.lower()
            if close:
                need(not args and stack and stack[-1]['tag']==name,'configuration nesting')
                stack.pop()
            else:
                need(len(stack)<8,'configuration depth')
                node=dict(tag=name,args=tuple((args or '').split()),values=[],children=[])
                (stack[-1]['children'] if stack else roots).append(node);stack.append(node)
        else:
            key,_,value=line.partition(' ')
            # CUPS accepts tabs as well as spaces between directive fields.
            parts=line.split(None,1);key=parts[0].lower();value=parts[1].strip() if len(parts)==2 else ''
            if stack:stack[-1]['values'].append((key,value))
            else:roots.append(dict(tag='directive',args=(key,value),values=[],children=[]))
    need(not stack,'unterminated configuration section')
    return roots


def all_nodes(nodes):
    for node in nodes:
        yield node
        yield from all_nodes(node['children'])


def assess_configuration(cupsd,printers,classes,cups_files):
    """Return counts/qualifiers only, with no raw configuration value leakage."""
    main=sections(cupsd);queue_roots=sections(printers);class_roots=sections(classes or b'');files=sections(cups_files)
    default=[n['args'][1] for n in main if n['tag']=='directive' and n['args'][0]=='defaultpolicy']
    policies=[n for n in main if n['tag']=='policy' and n['args']==('default',)]
    include=any(n['tag']=='directive' and n['args'][0] in ('include','includeoptional') for n in (*main,*files))
    include=include or any(k in ('include','includeoptional') for n in all_nodes(main) for k,v in n['values'])
    serverroot=[n['args'][1] for n in files if n['tag']=='directive' and n['args'][0]=='serverroot']
    private=[];policy_shape=False
    if len(policies)==1:
        policy=policies[0]
        private=[v.lower().split() for k,v in policy['values'] if k=='jobprivatevalues']
        policy_shape=all(child['tag']=='limit' and not child['children'] for child in policy['children']) and not any(
            k=='jobprivatevalues' for child in policy['children'] for k,v in child['values'])
    values=private[0] if len(private)==1 else (['default'] if not private else ['all'])
    visible=bool(values) and 'all' not in values and 'job-state' not in values
    if 'default' in values:visible=visible and values==['default']
    if 'none' in values:visible=visible and values==['none']
    records=[n for n in queue_roots if n['tag'] in ('printer','defaultprinter')]
    class_records=[n for n in class_roots if n['tag'] in ('class','defaultclass')]
    op_default=True
    for record in (*records,*class_records):
        vals=[v for k,v in record['values'] if k=='oppolicy']
        op_default=op_default and len(vals)<=1 and (not vals or vals==['default']) and not record['children']
    def declaration_shape(roots,tags):
        identifiers=[n for n in roots if n['tag']=='directive']
        return (len(identifiers)<=1 and all(n['args'][0]=='nextprinterid' and
                re.fullmatch('[1-9][0-9]{0,9}',n['args'][1]) and int(n['args'][1])<2**31 for n in identifiers) and
                all(n['tag'] in tags or n in identifiers for n in roots))
    shape=declaration_shape(queue_roots,('printer','defaultprinter')) and declaration_shape(class_roots,('class','defaultclass'))
    qualified=(len(default)<=1 and (not default or default==['default']) and not include and
               len(serverroot)<=1 and (not serverroot or serverroot==['/etc/cups']) and len(policies)==1 and
               policy_shape and visible and op_default and shape and len(records)==1 and not class_records and
               records[0]['args']==('HP_M1136',))
    return dict(profile='fixed-default-policy-job-state-visible' if qualified else 'unqualified-configuration',
                declared_printers=len(records),declared_classes=len(class_records),
                default_policy_single=len(policies)==1,job_state_not_configured_private=visible,
                all_declared_destinations_use_default_policy=op_default,include_present=include,
                default_policy_name_supported=(not default or default==['default']),
                policy_structure_supported=policy_shape,declaration_structure_supported=shape,
                only_expected_printer=(len(records)==1 and records[0]['args']==('HP_M1136',)),
                fixed_server_root=(not serverroot or serverroot==['/etc/cups']),
                all_users_scope_established=False,live_queries_performed=False,submit_permitted=False)


def identity(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_gid,s.st_size,s.st_nlink,s.st_mtime_ns,s.st_ctime_ns)


def inspect_file(path,maximum,optional=False):
    try:named=os.lstat(path)
    except FileNotFoundError:
        if optional:return b'',None
        raise
    need(stat.S_ISREG(named.st_mode) and named.st_uid==0 and not named.st_mode&0o022 and
         0<named.st_size<=maximum,'fixed system file metadata')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        need(identity(os.fstat(fd))==identity(named),'fixed file open changed')
        data=os.pread(fd,named.st_size+1,0)
        need(len(data)==named.st_size and identity(os.fstat(fd))==identity(named) and identity(os.lstat(path))==identity(named),
             'fixed file changed')
    finally:os.close(fd)
    return data,dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),identity=identity(named))


def inspect():
    u=os.uname()
    need((u.sysname,u.nodename,u.machine,os.getuid(),os.geteuid(),os.getcwd())==('Linux','printpi','armv6l',0,0,'/'),
         'fixed read-only root diagnostic')
    env={'PATH':'/usr/bin:/bin','LC_ALL':'C','SYSTEMD_COLORS':'0'}
    fields=('Id','LoadState','ActiveState','SubState','MainPID','InvocationID','Environment','EnvironmentFiles')
    def manager():
        p=subprocess.run(('/usr/bin/systemctl','show','--no-pager','--all','--property='+','.join(fields),'cups.service'),
                         stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,env=env)
        need(p.returncode==0 and not p.stderr and 0<len(p.stdout)<=8192,'CUPS unit metadata')
        row={}
        for line in p.stdout.decode('ascii').splitlines():
            key,sep,value=line.partition('=');need(sep and key in fields and key not in row,'CUPS unit fields');row[key]=value
        # systemctl may omit an empty array property even with --all. Verify
        # the two environment arrays via their typed D-Bus property values,
        # instead of interpreting a missing formatted row as an empty value.
        required={'Id','LoadState','ActiveState','SubState','MainPID','InvocationID'}
        need(required<=set(row)<=set(fields) and row['Id']=='cups.service' and row['LoadState']=='loaded' and
             row['ActiveState']=='active' and row['SubState']=='running' and re.fullmatch('[1-9][0-9]{0,9}',row['MainPID']) and
             re.fullmatch('[0-9a-f]{32}',row['InvocationID']),'running CUPS unit; observed keys='+','.join(sorted(row)))
        for prop,tag in (('Environment',b'as'),('EnvironmentFiles',b'a(sb)')):
            value=subprocess.run(('/usr/bin/busctl','--no-pager','get-property','org.freedesktop.systemd1',
                                  '/org/freedesktop/systemd1/unit/cups_2eservice','org.freedesktop.systemd1.Service',prop),
                                 stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,env=env)
            need(value.returncode==0 and not value.stderr and value.stdout.split()==[tag,b'0'],
                 'CUPS environment property is nonempty or unavailable')
        return {key:row[key] for key in sorted(required)}
    before=manager();pid=int(before['MainPID'])
    with open('/proc/%d/cmdline'%pid,'rb') as stream:cmd=stream.read(4097)
    need(cmd in (b'/usr/sbin/cupsd\0-l\0',b'/usr/sbin/cupsd\0-f\0'),'default CUPS command line')
    paths=('/etc/cups/cupsd.conf','/etc/cups/printers.conf','/etc/cups/classes.conf','/etc/cups/cups-files.conf')
    observed=[inspect_file(path,65536,path.endswith('/classes.conf')) for path in paths]
    profile=assess_configuration(*(item[0] for item in observed))
    binary,binary_fact=inspect_file('/usr/sbin/cupsd',2*1024*1024)
    package=subprocess.run(('/usr/bin/dpkg-query','-W','-f=${Version}\n${source:Package}\n${source:Version}\n','cups-daemon'),
                           stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,env=env)
    need(package.returncode==0 and not package.stderr and len(package.stdout)<=256,'CUPS package metadata')
    values=package.stdout.decode('ascii').splitlines()
    need(len(values)==3 and all(re.fullmatch('[a-zA-Z0-9.+:~_-]{1,100}',v) for v in values),'package metadata fields')
    sums,_=inspect_file('/var/lib/dpkg/info/cups-daemon.md5sums',65536)
    expected=[m[1].decode() for m in re.finditer(rb'^([a-f0-9]{32})  usr/sbin/cupsd$',sums,re.M)]
    need(len(expected)==1,'packaged scheduler entry')
    binary_matches=hashlib.md5(binary).hexdigest()==expected[0]
    # Read only process start time to establish that these server configuration
    # files predate the current process. This does not certify package origin.
    with open('/proc/%d/stat'%pid,'rb') as stream:stat_raw=stream.read(4097)
    end=stat_raw.rfind(b') ');parts=stat_raw[end+2:].split()
    need(end>0 and stat_raw.startswith(str(pid).encode()+b' (') and len(parts)==50 and parts[19].isdigit(),'CUPS lifetime')
    start_ns=time.time_ns()-time.clock_gettime_ns(time.CLOCK_BOOTTIME)+int(parts[19])*1_000_000_000//os.sysconf('SC_CLK_TCK')
    config_predates=all(observed[i][1]['identity'][-2]<start_ns-5_000_000_000 for i in (0,3))
    need(manager()==before,'CUPS unit changed during metadata read')
    for path,(raw,fact) in zip(paths,observed):
        fresh,new=inspect_file(path,65536,path.endswith('/classes.conf'))
        need(raw==fresh and fact==new,'CUPS policy file changed')
    return dict(schema='m1136-cups-policy-metadata-v1',package_version=values[0],source_package=values[1],source_version=values[2],
                scheduler_sha256=binary_fact['sha256'],scheduler_matches_local_package_manifest=binary_matches,
                configuration_predates_current_process=config_predates,service_environment_arrays_verified_empty=True,policy=profile,
                configuration_files={path:fact for path,(raw,fact) in zip(paths,observed)},
                current_service_pid=pid,current_service_invocation=before['InvocationID'],
                application_requests=0,services_modified=False,spool_read=False,credentials_read=False,device_opened=False)
