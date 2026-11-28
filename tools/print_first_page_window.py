# SPDX-License-Identifier: GPL-2.0-or-later
"""Single fixed-page maintenance actor, for a reviewed sealed-source root run.

Importing this module performs no action. It is not an installed root helper or
a generic service API. The operator must authorize the concrete scope and source
before the parent starts this actor. The root loader must supply project modules
as pinned in-memory sources; importing a working-tree module as root is forbidden.

BEGIN stops the four fixed units only after a durable exclusive window journal.
ISSUE waits for a separate sealed issuer. ARM verifies the parent's durable
intent. FINISH can restore only the originally active units after known child
exit, a recognized result and a new holder census. EOF/error never restores,
retries a print, resets the device or removes any consumed name.
"""
from contextlib import ExitStack
import hashlib
import json
import os
import re
import select
import stat
import subprocess
import tempfile

from tools import print_first_page_issue as issue
from tools import print_first_page_live_status as live
from driver_reimplementation.print_transport_outcome import assess_transport_outcome

UNITS=issue.UNITS
START_ORDER=('airsaned.service','cups.service','cups.path','cups.socket')
ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','SYSTEMD_COLORS':'0'}


class WindowFault(ValueError):
    pass


def need(value,why):
    if not value:raise WindowFault(why)


def snapshot():
    rows=issue.unit_states()
    for name,row in rows.items():
        need(row.get('UnitFileState') in ('enabled','disabled','static','indirect'),'missing installation state')
        # An inactive unit needs no invocation identity. systemctl can omit an
        # empty property: preserve that absence rather than claim a null ID.
        if 'InvocationID' in row:
            need(type(row['InvocationID']) is str and (not row['InvocationID'] or re.fullmatch('[0-9a-f]{32}',row['InvocationID'])),
                 'malformed unit lifetime')
        if row['ActiveState']=='active':
            expected=('running',) if name.endswith('.service') else ('listening','running') if name.endswith('.socket') else ('waiting','running')
            need(row['SubState'] in expected and type(row.get('InvocationID')) is str and
                 re.fullmatch('[0-9a-f]{32}',row['InvocationID']) and int(row['InvocationID'],16)>0,'unexpected active unit profile')
    return rows


def control(verb,name):
    need(verb in ('stop','start') and name in UNITS,'fixed service action')
    # A synchronous systemctl job return is required. Never kill/restart it on a
    # timeout or retry a command whose completion is unknown.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        child=subprocess.Popen(('/usr/bin/systemctl','--no-pager',verb,name),stdin=subprocess.DEVNULL,
                               stdout=out,stderr=err,close_fds=True,cwd='/',env=ENV)
        rc=wait_owned(child)
        out.seek(0);err.seek(0)
        stdout=out.read(4097);stderr=err.read(4097)
    need(len(stdout)<=4096 and len(stderr)<=4096,'service output bound')
    return dict(returncode=rc,stdout_bytes=len(stdout),stderr_bytes=len(stderr))


def wait_owned(child):
    try:return child.wait()
    except BaseException:
        # Retain and reap this known process even if the first wait was
        # interrupted. The original failure still prevents a success receipt.
        child.wait()
        raise


class Ledger:
    """Exclusive root-owned chained intent/return records; every append fsyncs.

    A failure permanently poisons this instance. Existing/partial files are
    never adopted. No callback after a failed write/sync can perform an action.
    """
    def __init__(self,anchor,stack):
        self.anchor=anchor;self.failed=True;self.seq=0;self.total=0;self.digest=bytes(32)
        self.fd=os.open('window.once',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=anchor)
        stack.callback(self.close)
        self.initial=os.fstat(self.fd)
        need(stat.S_ISREG(self.initial.st_mode) and
             (self.initial.st_uid,self.initial.st_gid,stat.S_IMODE(self.initial.st_mode),self.initial.st_nlink,self.initial.st_size)==
             (0,0,0o600,1,0),'new window journal metadata')
        self.failed=False

    def append(self,event,**facts):
        need(not self.failed and self.fd is not None,'window journal unavailable')
        self.failed=True
        body=issue.encoded(dict(sequence=self.seq,event=event,previous_sha256=self.digest.hex(),facts=facts))
        need(len(body)<=8192 and self.seq<96 and self.total+len(body)+1<=131072,'window journal bound')
        data=body+b'\n'
        before=os.fstat(self.fd)
        named=os.stat('window.once',dir_fd=self.anchor,follow_symlinks=False)
        need(issue.identity(before)==issue.identity(named) and os.path.samestat(before,self.initial) and
             (before.st_uid,before.st_gid,stat.S_IMODE(before.st_mode),before.st_nlink,before.st_size)==
             (0,0,0o600,1,self.total),'window journal changed')
        need(os.write(self.fd,data)==len(data),'short window record; consumed')
        need(os.pread(self.fd,len(data),self.total)==data,'window record readback')
        os.fsync(self.fd);os.fsync(self.anchor)
        after=os.fstat(self.fd)
        need(os.path.samestat(self.initial,after) and after.st_size==self.total+len(data) and
             issue.identity(os.stat('window.once',dir_fd=self.anchor,follow_symlinks=False))==issue.identity(after),
             'window journal changed after sync')
        self.total+=len(data);self.seq+=1;self.digest=hashlib.sha256(body).digest();self.failed=False

    def close(self):
        if self.fd is not None:
            fd=self.fd;self.fd=None;self.failed=True
            os.close(fd)


def issuer_process(scope,capsule,grant,ready,pin):
    """Only source attached by the sealed root loader can run the child issuer."""
    source=getattr(issue,'__sealed_source__',None);digest=getattr(issue,'__sealed_sha256__',None)
    need(type(source) is bytes and 0<len(source)<=48000 and type(digest) is str and
         hashlib.sha256(source).hexdigest()==digest,'sealed issuer source missing')
    program=('exec(compile(bytes.fromhex('+repr(source.hex())+'),"<sealed-issuer>","exec"))\n'
             'import sys\n'
             'v=json.loads(sys.stdin.buffer.read(16385))\n'
             'r=issue(bytes.fromhex(v["scope"]),bytes.fromhex(v["capsule"]),bytes.fromhex(v["grant"]),'
             'bytes.fromhex(v["ready"]),approved_scope_sha256=v["pin"])\n'
             'sys.stdout.buffer.write(encoded(r)+b"\\n");sys.stdout.buffer.flush()\n')
    request=issue.encoded(dict(scope=scope.hex(),capsule=capsule.hex(),grant=grant.hex(),ready=ready.hex(),pin=pin))
    need(len(request)<=16384,'issuer request bound')
    with tempfile.TemporaryFile() as src, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        src.write(request);src.seek(0)
        child=subprocess.Popen(('/usr/bin/python3.11','-I','-S','-B','-c',program),stdin=src,stdout=out,stderr=err,
                               close_fds=True,cwd='/',env=ENV)
        rc=wait_owned(child)
        out.seek(0);err.seek(0);raw=out.read(4097);stderr=err.read(4097)
    if rc!=0 or stderr or not 0<len(raw)<=4096:
        lines=stderr.splitlines();tail=lines[-1] if lines else b''
        why=tail.decode('ascii') if re.fullmatch(rb'IssueFault:[ -~]{1,256}',tail) else None
        raise WindowFault('issuer process did not return cleanly'+(': '+why if why else ''))
    receipt=json.loads(raw)
    need(type(receipt) is dict and raw==issue.encoded(receipt)+b'\n' and
         receipt.get('result')=='approval-publication-calls-returned' and
         receipt.get('grant_sha256')==hashlib.sha256(grant).hexdigest() and receipt.get('scope_sha256')==pin and
         receipt.get('decision_sent') is False and receipt.get('device_opened') is False,'issuer receipt')
    return dict(issuer_wait=rc,receipt=receipt)


def denied_report(stdout,stderr,parent_wait):
    if type(parent_wait) is not int or parent_wait!=2 or stderr!=b'' or type(stdout) is not bytes:return False
    expected=dict(stage='admission',transport_called=False,transport_result='argument',confirmed_bytes=0,bulk_calls=0,
                  audit_callbacks=0,audit_delivered=0,audit_failed=0,release_returned=0,close_returned=0,exit_returned=0,
                  journal_created=0,journal_failed=0,journal_finished=0,journal_close_uncertain=0,acknowledged_records=0,
                  exit_code_candidate=2,safe_to_retry=False,device_print_verified=False)
    try:row=json.loads(stdout)
    except (ValueError,UnicodeError):return False
    return type(row) is dict and set(row)==set(expected) and all(type(row[k]) is type(v) and row[k]==v for k,v in expected.items())


class Window:
    """One process, one BEGIN/ISSUE/ARM/FINISH sequence, no recovery constructor."""
    def __init__(self,scope_bytes,capsule,ready,*,approved_scope_sha256):
        u=os.uname()
        need((u.sysname,u.nodename,u.machine,os.getuid(),os.geteuid(),os.getgid(),os.getegid())==
             ('Linux','printpi','armv6l',0,0,0,0),'root printpi maintenance actor required')
        self.scope=issue.parse_scope(scope_bytes,approved_scope_sha256)
        issue.validate_capsule(self.scope,capsule)
        self.scope_bytes=scope_bytes;self.capsule=capsule;self.ready=ready;self.pin=approved_scope_sha256
        self.candidate=issue.child_context(ready)
        need(self.candidate['plan']==issue.sha(capsule) and
             self.candidate['registry']==(self.scope['registry']['dev'],self.scope['registry']['ino']),'window candidate binding')
        self.owner=os.getpid();self.phase='new';self.stack=ExitStack();self.active=True
        self.log=None;self.grant=None;self.stopped=set();self.restored=set()
        try:
            self.pidfd=os.pidfd_open(self.candidate['child'][0],0);self.stack.callback(os.close,self.pidfd)
            self.poller=select.poll();self.poller.register(self.pidfd,select.POLLIN)
            self.alive()
            self.anchor,self.root,self.recheck,self.read_fixed=self.stack.enter_context(issue.borrow_registry(self.scope,capsule))
        except BaseException:
            self.active=False;self.stack.close();raise

    def alive(self):
        need(not self.poller.poll(0) and issue.child_context(self.ready)==self.candidate,'original READY child no longer alive')

    def check_phase(self,*allowed):
        need(self.active and os.getpid()==self.owner and self.phase in allowed and
             (self.log is None or not self.log.failed),'window phase unavailable')

    def states(self,*,restoring=False):
        rows=snapshot()
        for name,row in rows.items():
            before=self.original[name]
            need(all(row[k]==before[k] for k in ('LoadState','UnitFileState','Triggers','TriggeredBy')),'unit configuration changed')
            active=row['ActiveState']=='active'
            if restoring:
                need(not active or name in self.restored,'unexpected activation during restore')
            else:
                need(not active or (before['ActiveState']=='active' and name not in self.stopped),
                     'unit activated or reactivated during pause')
                if active:need(row['InvocationID']==before['InvocationID'],'unit lifetime changed before stop')
                else:self.stopped.add(name)
        return rows

    def begin(self):
        self.check_phase('new');self.phase='failed'
        self.alive();self.recheck();self.original=snapshot()
        # The current live producer requires active socket and both services.
        # An already inactive path is permitted and will never be started.
        status=live.survey()
        need(status.get('queue_coverage')=='pinned-cups-2.4.2-valid-active-job-list' and
             status.get('scanner',{}).get('classification')=='reported-idle-no-nonterminal-jobs' and
             status.get('scanner',{}).get('nonterminal_jobs')==0 and snapshot()==self.original,
             'live idle report or unit bookends do not match')
        self.alive();self.recheck()
        self.log=Ledger(self.anchor,self.stack)
        self.log.append('window-begin',scope_sha256=self.pin,capsule_sha256=issue.sha(self.capsule).hex(),
                        child_pid=self.candidate['child'][0],parent_pid=self.candidate['parent'][0],units=self.original,
                        queue_coverage=status['queue_coverage'])
        for name in UNITS:
            rows=self.states()
            if rows[name]['ActiveState']=='inactive':continue
            self.alive();self.recheck();self.log.append('stop-intent',unit=name)
            result=control('stop',name)
            self.log.append('stop-return',unit=name,**result)
            need(result==dict(returncode=0,stdout_bytes=0,stderr_bytes=0),'stop command returned failure or output')
            rows=self.states();need(rows[name]['ActiveState']=='inactive','stop did not reach inactive')
        self.quiet();self.log.append('window-paused',units=self.states())
        self.phase='paused'
        return dict(result='fixed-window-paused',scope_sha256=self.pin,original_active=[n for n in UNITS if self.original[n]['ActiveState']=='active'],
                    decision_sent=False)

    def quiet(self):
        self.recheck();self.alive();rows=self.states()
        need(all(row['ActiveState']=='inactive' for row in rows.values()),'window is not paused')
        issue.paused_units();return issue.device_holders(self.scope)

    def publish(self,grant):
        self.check_phase('paused');self.phase='failed'
        self.quiet();self.log.append('issuer-intent',grant_sha256=issue.sha(grant).hex())
        result=issuer_process(self.scope_bytes,self.capsule,grant,self.ready,self.pin)
        need(type(result.get('issuer_wait')) is int and result['issuer_wait']==0,'issuer wait is not clean')
        receipt=result['receipt']
        need((receipt.get('child_pid'),receipt.get('parent_pid'),receipt.get('registry_dev'),receipt.get('registry_ino'))==
             (self.candidate['child'][0],self.candidate['parent'][0],*self.candidate['registry']),'issuer candidate changed')
        self.quiet();self.grant=grant
        need(self.read_fixed(self.anchor,'approval',256,0,0o444)==grant,'issuer publication differs')
        self.log.append('issuer-return',**result);self.phase='issued';return result

    def arm(self):
        self.check_phase('issued');self.phase='failed'
        fields=issue.PACKET.unpack(self.ready)
        request=issue.PACKET.pack(fields[0],2,*fields[2:8],issue.sha(self.grant),bytes.fromhex(self.pin))
        need(self.read_fixed(self.root,'admission.intent',192,1000,0o600)==request,'parent intent differs')
        named=os.stat('admission.intent',dir_fd=self.root,follow_symlinks=False)
        fd=os.open('admission.intent',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=self.root)
        try:
            need(issue.identity(os.fstat(fd))==issue.identity(named) and os.pread(fd,193,0)==request,'parent intent changed before sync')
            os.fsync(fd);os.fsync(self.root)
            need(issue.identity(os.fstat(fd))==issue.identity(named) and
                 issue.identity(os.stat('admission.intent',dir_fd=self.root,follow_symlinks=False))==issue.identity(named),
                 'parent intent changed during sync')
        finally:os.close(fd)
        self.quiet()
        fields=issue.GRANT.unpack(self.grant)
        now=issue.time.clock_gettime_ns(issue.time.CLOCK_BOOTTIME)
        need(fields[9]<=now<fields[10] and issue.boot_digest()==fields[5],'grant expired before arm')
        need(self.read_fixed(self.root,'admission.intent',192,1000,0o600)==request,'parent intent changed after sync')
        self.log.append('go-window-return',grant_sha256=issue.sha(self.grant).hex())
        self.phase='armed';return dict(result='fixed-go-window-returned',decision_sent=False)

    def finish(self,stdout,stderr,parent_wait):
        self.check_phase('paused','issued','armed');prior=self.phase;self.phase='failed'
        need(type(parent_wait) is int and -255<=parent_wait<=255 and type(stdout) is bytes and type(stderr) is bytes and
             len(stdout)<=8192 and len(stderr)<=8192,'bounded parent process receipts')
        events=self.poller.poll(0)
        need(len(events)==1 and events[0][0]==self.pidfd and events[0][1] and
             not events[0][1]&~(select.POLLIN|select.POLLHUP),'original child exit not observed')
        self.recheck();rows=self.states()
        need(all(row['ActiveState']=='inactive' for row in rows.values()),'unit active before cleanup assessment')
        leaf=self.capsule[168:200].hex()+'.pjt'
        if denied_report(stdout,stderr,parent_wait):
            try:os.stat(leaf,dir_fd=self.root,follow_symlinks=False)
            except FileNotFoundError:pass
            else:raise WindowFault('denial has native journal')
            result='known-admission-denial'
        else:
            need(prior=='armed','normal transport without armed window')
            size=os.stat(leaf,dir_fd=self.root,follow_symlinks=False).st_size
            need(0<size<=2_097_152,'native journal bound')
            journal=self.read_fixed(self.root,leaf,size,1000,0o600)
            outcome=assess_transport_outcome(self.capsule,journal,stdout=stdout,stderr=stderr,parent_wait=parent_wait)
            need(outcome.classification=='matching-host-return-reports-only','unknown or incomplete transport outcome')
            result=outcome.classification
        census=issue.device_holders(self.scope);self.recheck()
        self.log.append('known-child-cleanup',classification=result,parent_wait=parent_wait,holder_processes=census['processes'])
        for name in START_ORDER:
            if self.original[name]['ActiveState']!='active':continue
            self.recheck();self.states(restoring=True)
            self.log.append('start-intent',unit=name)
            # systemd may activate another originally active unit through a
            # declared edge. Only the original active set is permitted here.
            self.restored.add(name)
            if name=='cups.service' and self.original['cups.socket']['ActiveState']=='active':self.restored.add('cups.socket')
            reply=control('start',name);self.log.append('start-return',unit=name,**reply)
            need(reply==dict(returncode=0,stdout_bytes=0,stderr_bytes=0),'restore command returned failure or output')
            need(self.states(restoring=True)[name]['ActiveState']=='active','restore did not reach active')
        final=self.states(restoring=True)
        need(all(final[n]['ActiveState']==self.original[n]['ActiveState'] for n in UNITS),'original active set not restored')
        self.log.append('window-finished',classification=result,units=final,paper_verified=False,retry_allowed=False)
        self.phase='finished'
        return dict(result='original-active-set-restored',classification=result,paper_verified=False,retry_allowed=False)

    def close(self):
        if self.active:
            self.active=False;self.stack.close()


def serve(reader,writer,*,approved_scope_sha256):
    """One bounded newline RPC stream from the owned parent; no reconnect/retry.

    The trusted loader supplies the approved digest independently of the input.
    Failure exits the actor; it never runs a compensating action automatically.
    """
    window=None
    try:
        for sequence in range(4):
            raw=reader.readline(32769)
            need(0<len(raw)<=32768 and raw.endswith(b'\n'),'missing/bounded window request')
            row=json.loads(raw);need(type(row) is dict and row.get('sequence')==sequence and type(row.get('sequence')) is int,'RPC sequence')
            op=row.get('op')
            if sequence==0 and op=='begin' and set(row)=={'sequence','op','scope','capsule','ready'}:
                window=Window(*(bytes.fromhex(row[k]) for k in ('scope','capsule','ready')),approved_scope_sha256=approved_scope_sha256)
                result=window.begin()
            elif window is not None and op=='issue' and set(row)=={'sequence','op','grant'}:result=window.publish(bytes.fromhex(row['grant']))
            elif window is not None and op=='arm' and set(row)=={'sequence','op'}:result=window.arm()
            elif window is not None and op=='finish' and set(row)=={'sequence','op','stdout','stderr','parent_wait'}:
                result=window.finish(bytes.fromhex(row['stdout']),bytes.fromhex(row['stderr']),row['parent_wait'])
            else:raise WindowFault('unsupported window request')
            writer.write(issue.encoded(dict(sequence=sequence,result=result))+b'\n');writer.flush()
            if window.phase=='finished':return
        raise WindowFault('window request bound without finish')
    finally:
        if window is not None:window.close()
