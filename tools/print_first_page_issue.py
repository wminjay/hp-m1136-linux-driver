# SPDX-License-Identifier: GPL-2.0-or-later
"""Issue only the independently reviewed fixed-page approval on printpi.

Stdlib-only source for an isolated, sealed-source root invocation. Never import
working-tree modules as root. This file is NOT an installed privileged helper.
The external reviewed scope digest is supplied by the approved invocation, not
read from the candidate. A trusted operator must authorize that invocation.

No service control, device open, directory creation, alternate root, repair,
unlink or retry. Requires the known child at READY, already-paused units and
an actual holder census before and after publication. A failure consumes any
created approval and is never repaired, even if its bytes later look valid.
The parent may send no request without the actual issuer wait and return.
"""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
import re
import shlex
import stat
import struct
import subprocess
import time

GRANT = struct.Struct('>16s32s32s32s32s32sIIQQQQQ32x')
PACKET = struct.Struct('>16sB7xIIQQ32s32s32s32s16x')
SEAL = struct.Struct('>8sIIIQQ32s')
STAMP = struct.Struct('>8sQQ')
BACKEND = 'bb00f6b455f632adc6d1f207b9c9019e345878dc8eef3b9dab21f21c2c3d5b97'
BACKEND_BYTES = 50048
MANIFEST = '2dc06d8992cace8d331654711c02cd788f7c1f3e416b88f9b10ee21c07492b4d'
JOB = '5fdd2ce82d546594c6ea2332176c30d5fe8803450bb4eb6627211ad3c8428623'
UNITS = ('cups.socket','cups.path','cups.service','airsaned.service')
UNIT_FIELDS = ('Id','LoadState','ActiveState','SubState','Job','Triggers','TriggeredBy','UnitFileState','InvocationID')


class IssueFault(ValueError):
    pass


class HolderCensusChanged(IssueFault):
    """The process roster changed while the device identity remained stable."""


def need(value, why):
    if not value:
        raise IssueFault(why)


def sha(data):
    return hashlib.sha256(data).digest()


def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')


def parse_scope(data, external_pin):
    need(type(data) is bytes and 0<len(data)<=4096 and type(external_pin) is str and
         re.fullmatch('[0-9a-f]{64}',external_pin) and sha(data).hex()==external_pin,'reviewed scope digest')
    value=json.loads(data)
    need(type(value) is dict and encoded(value)==data,'canonical scope')
    address=value.get('device',{}).get('address') if type(value.get('device')) is dict else None
    reg=value.get('registry')
    need(type(address) is int and 1<=address<=127 and type(reg) is dict and set(reg)=={'dev','ino'} and
         all(type(reg[k]) is int and low<=reg[k]<2**64 for k,low in (('dev',0),('ino',1))),'scope observations')
    expected=dict(schema='m1136-first-page-issue-scope-v1',backend_sha256=BACKEND,backend_bytes=BACKEND_BYTES,
                  manifest_sha256=MANIFEST,job_sha256=JOB,job_bytes=2807,
                  device=dict(bus=1,address=address,ports=[1,3],serial='000000000QHDAGR6PR1a'),
                  budgets=dict(call_ms=5000,total_ms=20000),registry=reg,stop_units=list(UNITS),
                  restore='original-active-only-after-known-host-cleanup',new_submissions='operator-coordinated-quiet',
                  attempts=1,retry='never-after-unknown')
    need(encoded(expected)==data,'scope outside single reviewed candidate')
    return value


def read_file(path, maximum):
    """Fixed proc/sysfs metadata only; no body supplied by the caller as a path."""
    with open(path,'rb',buffering=0) as stream:
        chunks=[]; length=0
        for _ in range(128):
            block=stream.read(min(4096,maximum+1-length))
            if not block:return b''.join(chunks)
            chunks.append(block); length+=len(block); need(length<=maximum,'metadata byte bound')
    raise IssueFault('metadata read-call bound')


def process(pid):
    need(type(pid) is int and 1<pid<2**31,'retained process ID')
    raw=read_file('/proc/%d/stat'%pid,4096)
    end=raw.rfind(b') '); prefix=str(pid).encode()+b' ('
    need(raw.startswith(prefix) and end>=len(prefix) and raw.endswith(b'\n') and raw.count(b'\n')==1,'process stat framing')
    fields=raw[end+2:-1].split(b' ')
    need(len(fields)==50 and fields[0] in (b'R',b'S',b'D') and all(re.fullmatch(rb'-?[0-9]{1,20}',v) for v in fields[1:]) and
         int(fields[17])==1 and 0<int(fields[19])<2**64,'living single-threaded process')
    s=os.stat('/proc/%d'%pid,follow_symlinks=False)
    need(stat.S_ISDIR(s.st_mode) and s.st_uid==1000,'ordinary process ownership')
    return (pid,int(fields[1]),int(fields[19]))


def child_context(ready):
    """Non-mutating candidate observation, also usable by an ordinary parent."""
    need(type(ready) is bytes and len(ready)==PACKET.size,'READY size')
    fields=PACKET.unpack(ready)
    magic,op,child,parent,dev,ino,plan,session,grant,scope=fields
    need(magic==b'M1136FIRSTGATE1\0' and op==1 and PACKET.pack(*fields)==ready and
         child!=parent and any(plan) and any(session) and grant==scope==bytes(32),'canonical READY')
    parent_fact=process(parent); child_fact=process(child)
    need(child_fact[1]==parent,'direct supervised child')
    cmd=read_file('/proc/%d/cmdline'%child,4096).split(b'\0')
    need(len(cmd)==8 and cmd[-1]==b'' and cmd[1]==b'--first-page-supervised' and
         cmd[6]==session.hex().encode() and all(re.fullmatch(rb'[1-9][0-9]{0,9}',v) for v in cmd[2:6]),'supervised command line')
    root_fd=int(cmd[2]); bundle_fd=int(cmd[3]); ready_fd=int(cmd[4]); decision_fd=int(cmd[5])
    need(len({root_fd,bundle_fd,ready_fd,decision_fd})==4 and min(root_fd,bundle_fd,ready_fd,decision_fd)>=3,'distinct inherited descriptors')
    held=os.stat('/proc/%d/fd/%d'%(child,root_fd))
    need(stat.S_ISDIR(held.st_mode) and (held.st_dev,held.st_ino,held.st_uid,held.st_gid,stat.S_IMODE(held.st_mode))==
         (dev,ino,1000,1000,0o700),'child registry descriptor')
    path='/proc/%d/exe'%child
    before=os.stat(path)
    need(stat.S_ISREG(before.st_mode) and before.st_uid==1000 and stat.S_IMODE(before.st_mode)==0o500 and
         before.st_nlink==1 and before.st_size==BACKEND_BYTES,'child final image metadata')
    image=read_file(path,BACKEND_BYTES)
    need(len(image)==BACKEND_BYTES and sha(image).hex()==BACKEND and identity(os.stat(path))==identity(before),'child final image bytes')
    need(process(parent)==parent_fact and process(child)==child_fact,'candidate lifetime changed')
    return dict(parent=parent_fact,child=child_fact,registry=(dev,ino),plan=plan,session=session,build=sha(image))


def identity(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_gid,s.st_size,s.st_nlink,s.st_mtime_ns,s.st_ctime_ns)


def unit_states(*, masked_boot=False):
    # Metadata is public. A root caller deliberately queries as uid 1000;
    # an ordinary caller keeps its existing credentials and cannot gain them.
    credentials=dict(user=1000,group=1000,extra_groups=()) if os.geteuid()==0 else {}
    args=('/usr/bin/systemctl','show','--no-pager','--all','--property='+','.join(UNIT_FIELDS),*UNITS)
    result=subprocess.run(args,**credentials,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,cwd='/',
                          env={'PATH':'/usr/bin:/bin','LC_ALL':'C','SYSTEMD_COLORS':'0'})
    need(result.returncode==0 and not result.stderr and 0<len(result.stdout)<=8192,'unit query')
    units={}
    for block in result.stdout.decode('ascii').strip().split('\n\n'):
        row={}
        for line in block.splitlines():
            key,sep,value=line.partition('='); need(sep and key in UNIT_FIELDS and key not in row,'unit fields'); row[key]=value
        required={'Id','LoadState','ActiveState','SubState','Job'}
        need(required<=set(row)<=set(UNIT_FIELDS) and row['Id'] in UNITS and row['Id'] not in units and
             (row['LoadState']=='loaded' or masked_boot and row['LoadState']=='masked') and not row['Job'],
             'unloaded unit or pending unit job')
        need((row['ActiveState'],row['SubState']) in
             (('inactive','dead'),('active','running'),('active','listening'),('active','waiting')),'transitional or failed unit')
        units[row['Id']]=row
    need(set(units)==set(UNITS),'unit coverage')
    if any(row['LoadState'] == 'masked' for row in units.values()):
        need(all((row['LoadState'], row.get('UnitFileState'), row['ActiveState'], row['SubState']) ==
                 ('masked', 'masked', 'inactive', 'dead') for row in units.values()),
             'incomplete independent boot service masks')
        from tools import m1136_boot_mode
        m1136_boot_mode.check_links(complete=True)
        return units
    for row in units.values():
        for prop in ('Triggers','TriggeredBy'):
            path='/org/freedesktop/systemd1/unit/'+row['Id'].replace('.','_2e')
            reply=subprocess.run(('/usr/bin/busctl','--no-pager','get-property','org.freedesktop.systemd1',path,
                                  'org.freedesktop.systemd1.Unit',prop),**credentials,
                                 stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,cwd='/',
                                 env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
            need(reply.returncode==0 and not reply.stderr and 0<len(reply.stdout)<=1024,'unit activation array query')
            words=shlex.split(reply.stdout.decode('ascii'))
            need(len(words)>=2 and words[0]=='as' and words[1].isdigit() and int(words[1])==len(words)-2 and
                 set(words[2:])<=set(UNITS),'unreviewed activation edge')
            row[prop]=' '.join(sorted(words[2:]))
    return units


def paused_units():
    units=unit_states()
    need(all((row['ActiveState'],row['SubState'])==('inactive','dead') for row in units.values()),
         'approved units are not quiescent')
    return encoded(units)


def validate_capsule(scope,capsule):
    need(type(capsule) is bytes and len(capsule)==280,'fixed capsule size')
    need(capsule[:8]==b'M1136P1\0' and capsule[8:12]==bytes(4) and
         not any(capsule[30:36]+capsule[56:168]) and any(capsule[168:200]),'canonical first-page capsule')
    need(struct.unpack_from('>III',capsule,12)==(2807,5000,20000) and
         capsule[24:30]==bytes((1,scope['device']['address'],2,20,1,3)) and
         capsule[36:56]==b'000000000QHDAGR6PR1a' and capsule[200:232].hex()==MANIFEST and capsule[232:264].hex()==JOB and
         struct.unpack_from('>QQ',capsule,264)==(scope['registry']['dev'],scope['registry']['ino']),
         'fixed page/target/budgets/registry')


@contextmanager
def borrow_registry(scope,capsule):
    """Borrow only the provisioned root; no create, alternate path or repair.

    The yielded functions are valid only inside this context. Every descriptor
    is closed once even when another close raises. A lost close return is never
    retried on a possibly recycled descriptor.
    """
    validate_capsule(scope,capsule)
    dev,ino=scope['registry']['dev'],scope['registry']['ino']
    flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC
    active=True
    with ExitStack() as stack:
        held=[]
        def check_dirs():
            need(active,'registry borrow ended')
            for name,parent,fd,initial,owner in held:
                for s in (os.fstat(fd),os.stat(name,dir_fd=parent,follow_symlinks=False)):
                    need(os.path.samestat(initial,s) and stat.S_ISDIR(s.st_mode) and s.st_nlink>0,'fixed directory changed')
                    if owner is None:need(s.st_uid==0 and not s.st_mode&0o022,'untrusted ancestor')
                    else:need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==owner,'fixed directory owner/mode')
        def directory(name,parent,owner):
            fd=os.open(name,flags|os.O_DIRECTORY,dir_fd=parent); stack.callback(os.close,fd)
            initial=os.fstat(fd); held.append((name,parent,fd,initial,owner)); check_dirs(); return fd
        def read_fixed(parent,name,size,uid,mode):
            need(active,'registry borrow ended')
            named=os.stat(name,dir_fd=parent,follow_symlinks=False)
            need(stat.S_ISREG(named.st_mode) and named.st_uid==uid and (uid!=0 or named.st_gid==0) and
                 named.st_nlink==1 and stat.S_IMODE(named.st_mode)==mode and named.st_size==size,'fixed file metadata')
            fd=os.open(name,flags|os.O_NONBLOCK,dir_fd=parent)
            try:
                need(identity(os.fstat(fd))==identity(named),'fixed file replaced')
                data=os.pread(fd,size+1,0)
                need(len(data)==size and identity(os.fstat(fd))==identity(named) and
                     identity(os.stat(name,dir_fd=parent,follow_symlinks=False))==identity(named),'fixed file readback')
                return data
            finally:os.close(fd)
        parent=None
        for name in ('/','var','lib'):parent=directory(name,parent,None)
        anchor=directory('m1136-first-page',parent,(0,0,0o755))
        root=directory('registry',anchor,(1000,1000,0o700))
        seal=SEAL.pack(b'M1136S1\0',scope['device']['address'],5000,20000,dev,ino,sha(capsule))
        def recheck():
            check_dirs();s=os.fstat(root)
            try:os.stat('renew.once',dir_fd=anchor,follow_symlinks=False)
            except FileNotFoundError:pass
            else:raise IssueFault('registry renewal is pending or has an unknown result')
            need((s.st_dev,s.st_ino)==(dev,ino) and
                 read_fixed(anchor,'registry.id',24,0,0o444)==STAMP.pack(b'M1136R1\0',dev,ino),'fixed registry stamp')
            need(read_fixed(root,'parent.once',SEAL.size,1000,0o600)==seal,'parent reservation')
        recheck()
        try:yield anchor,root,recheck,read_fixed
        finally:active=False


def scan_interface_identity(base):
    """Describe the same physical interfaces and any registered print node."""
    device=os.path.realpath(base,strict=True)
    port=os.stat(device,follow_symlinks=False)
    need(stat.S_ISDIR(port.st_mode) and port.st_uid==0,'fixed scanner port identity')
    interfaces=[]
    print_node=None
    for index in range(3):
        name='1-1.3:1.%d'%index
        interface=os.path.realpath('/sys/bus/usb/devices/'+name,strict=True)
        info=os.stat(interface,follow_symlinks=False)
        need(interface==device+'/'+name and stat.S_ISDIR(info.st_mode) and info.st_uid==0 and
             read_file(interface+'/bInterfaceNumber',16).strip()==b'%02x'%index and
             read_file(interface+'/bInterfaceClass',16).strip()==(b'07' if index==0 else b'ff'),
             'fixed scanner interface metadata')
        interfaces.append((info.st_dev,info.st_ino))
        driver=interface+'/driver'
        try:binding=os.lstat(driver)
        except FileNotFoundError:continue
        need(index==0 and stat.S_ISLNK(binding.st_mode) and binding.st_uid==0 and
             os.path.realpath(driver,strict=True)=='/sys/bus/usb/drivers/usblp',
             'interface remains bound outside the fixed usblp print binding')
        with os.scandir(interface+'/usbmisc') as entries:
            entry=next(entries,None)
            need(entry is not None and re.fullmatch(r'lp(?:0|[1-9][0-9]{0,2})',entry.name) and
                 next(entries,None) is None,'fixed usblp registration')
        leaf=entry.name;minor=int(leaf[2:]);node=interface+'/usbmisc/'+leaf
        info=os.stat(node,follow_symlinks=False)
        need(minor<=255 and stat.S_ISDIR(info.st_mode) and info.st_uid==0 and
             os.path.realpath('/sys/class/usbmisc/'+leaf,strict=True)==node and
             read_file(node+'/dev',32).strip()==b'180:%d'%minor,'fixed usblp character identity')
        print_node=(os.makedev(180,minor),(info.st_dev,info.st_ino),identity(binding))
    return (port.st_dev,port.st_ino),(tuple(interfaces),print_node)


def same_scan_connection(before,after):
    # Successful usbfs ioctls update the character inode's ctime. Each holder
    # census checks it internally, but authorized transfers can change it.
    return (before['node_identity'][:3]==after['node_identity'][:3] and
            before['scan_port_identity']==after['scan_port_identity'] and
            before['scan_interface_identity']==after['scan_interface_identity'])


def device_holders(scope,*,scanner=False):
    """Root metadata census only. No USB open, payload, reset, signal or command."""
    address=scope['device']['address']; base='/sys/bus/usb/devices/1-1.3/'
    expected={'idVendor':'03f0','idProduct':'042a','serial':'000000000QHDAGR6PR1a','devpath':'1.3',
              'busnum':'1','devnum':str(address),'dev':'189:%d'%(address-1),'bConfigurationValue':'1','bNumInterfaces':'3'}
    def target():
        for leaf,value in expected.items():need(read_file(base+leaf,128).strip()==value.encode(),'physical port metadata changed')
        need(sha(read_file(base+'descriptors',103)).hex()=='e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20','descriptor cache')
        scan_identity=None
        if scanner:
            scan_identity=scan_interface_identity(base)
        else:
            for i in range(3):need(not os.path.lexists('/sys/bus/usb/devices/1-1.3:1.%d/driver'%i),'interface remains bound')
        s=os.lstat('/dev/bus/usb/001/%03d'%address)
        need(stat.S_ISCHR(s.st_mode) and s.st_rdev==os.makedev(189,address-1),'USB node identity')
        return (s.st_dev,s.st_ino,s.st_rdev,s.st_ctime_ns),scan_identity
    def names(path,limit):
        result=set()
        with os.scandir(path) as entries:
            for entry in entries:
                if entry.name.isascii() and entry.name.isdecimal():
                    need(len(result)<limit and len(entry.name)<=10,'process census bound'); result.add(int(entry.name))
        return result
    def roster():
        result=set()
        for pid in names('/proc',512):
            for tid in names('/proc/%d/task'%pid,2048-len(result)):result.add((pid,tid))
        need(result,'empty process census'); return result
    before=target(); tasks=roster(); visits=0
    node,scan_identity=before
    guarded={node[2]}
    if scanner:
        port,interfaces=scan_identity
        _,print_node=interfaces
        if print_node is not None:guarded.add(print_node[0])
    for pid,tid in sorted(tasks):
        directory=os.open('/proc/%d/task/%d/fd'%(pid,tid),os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    need(entry.name.isascii() and entry.name.isdecimal() and visits<32768,'fd census bound')
                    visits+=1; s=os.stat(entry.name,dir_fd=directory)
                    need(not(stat.S_ISCHR(s.st_mode) and s.st_rdev in guarded),'USB holder remains')
        finally:os.close(directory)
    after_tasks=roster()
    need(target()==before,'USB node identity changed during holder census')
    if after_tasks!=tasks:
        raise HolderCensusChanged('holder census changed')
    for family in ('tcp','tcp6'):
        rows=read_file('/proc/self/net/'+family,524288).splitlines(); need(0<len(rows)<=4097,'socket census bound')
        for line in rows[1:]:
            fields=line.split(); need(len(fields)>=10,'socket row')
            local=int(fields[1].split(b':')[-1],16); remote=int(fields[2].split(b':')[-1],16)
            if {local,remote}&{631,8090,6566}:
                need(fields[3] in (b'06',b'07'),'printer/scanner listener or connection remains')
    report=dict(processes=len({p for p,t in tasks}),tasks=len(tasks),fd_metadata_visits=visits,node_identity=node)
    if scanner:
        need(target()==before,'USB scan identity changed during socket census')
        report.update(scan_port_identity=port,scan_interface_identity=interfaces)
    return report


def boot_digest():
    raw=read_file('/proc/sys/kernel/random/boot_id',37)
    need(re.fullmatch(rb'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\n',raw),'boot ID')
    return sha(raw[:-1])


def issue(scope_bytes,capsule,grant,ready,*,approved_scope_sha256):
    """Consume the fixed approval name only after all independently checked facts.

    The caller must already have explicit authority for the reviewed scope and
    this administrative publication. Neither this API nor scope parsing grants
    permission. The returned receipt is valid only with the actual process wait.
    """
    u=os.uname()
    need((u.sysname,u.nodename,u.machine,os.getuid(),os.geteuid(),os.getgid(),os.getegid())==
         ('Linux','printpi','armv6l',0,0,0,0),'root printpi issuer required')
    scope=parse_scope(scope_bytes,approved_scope_sha256)
    validate_capsule(scope,capsule)
    need(type(grant) is bytes and len(grant)==GRANT.size,'fixed grant size')
    candidate=child_context(ready)
    fields=GRANT.unpack(grant)
    magic,plan,build,session,policy,boot,parent,uid,start,begin,end,dev,ino=fields
    need(magic==b'M1136APPROVAL1\0\0' and GRANT.pack(*fields)==grant and
         all(any(v) for v in (plan,build,session,policy,boot)) and
         plan==sha(capsule)==candidate['plan'] and build==candidate['build'] and session==candidate['session'] and
         policy.hex()==approved_scope_sha256 and boot==boot_digest() and
         (parent,uid,start)==(candidate['parent'][0],1000,candidate['parent'][2]) and
         (dev,ino)==candidate['registry']==struct.unpack_from('>QQ',capsule,264)==(scope['registry']['dev'],scope['registry']['ino']) and
         0<begin<end<2**64 and end-begin<=120_000_000_000,'grant binding')
    def valid():
        now=time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        need(begin<=now<end and child_context(ready)==candidate and boot_digest()==boot,'grant expired or candidate changed')
    valid(); units=paused_units(); census=device_holders(scope)
    with borrow_registry(scope,capsule) as (anchor,root,recheck,read_fixed):
        # No publication before all observations return. Their equality is a
        # bookend observation, not whole-machine exclusivity or future truth.
        valid(); need(paused_units()==units,'unit state changed'); device_holders(scope); recheck()
        fd=os.open('approval',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=anchor)
        try:
            initial=os.fstat(fd)
            need(stat.S_ISREG(initial.st_mode) and (initial.st_uid,initial.st_gid,stat.S_IMODE(initial.st_mode),initial.st_size,initial.st_nlink)==
                 (0,0,0o600,0,1),'new approval metadata')
            need(os.write(fd,grant)==len(grant),'short approval write; consumed')
            need(os.pread(fd,len(grant)+1,0)==grant,'approval readback')
            os.fchmod(fd,0o444)
            os.fsync(fd); os.fsync(anchor)
            need(os.path.samestat(initial,os.fstat(fd)),'approval identity changed')
        finally:os.close(fd)
        recheck(); need(read_fixed(anchor,'approval',len(grant),0,0o444)==grant,'published approval differs')
        valid(); need(paused_units()==units,'unit state changed after publication'); device_holders(scope); recheck()
    return dict(result='approval-publication-calls-returned',grant_sha256=sha(grant).hex(),scope_sha256=approved_scope_sha256,
                registry_dev=dev,registry_ino=ino,parent_pid=parent,child_pid=candidate['child'][0],
                observed_processes=census['processes'],decision_sent=False,device_opened=False)
