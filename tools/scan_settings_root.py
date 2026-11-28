"""One sealed-source root maintenance window for a GET-settings-only child.

Not installed/setuid. Existing status/service helpers are loaded as pinned
in-memory sources. The native executable runs as jamie, never root. Uses a
separate evidence directory; leaves the consumed print registry untouched.
"""
from contextlib import ExitStack
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys

from tools import print_first_page_window as window
from tools import print_first_page_live_status as live
from tools import print_first_page_issue as issue


def need(value,reason):
    if not value:raise ValueError(reason)


def native_result(raw,diagnostic,returncode):
    """Validate the fixed query result, not a scan completion or image."""
    need(returncode==0 and len(raw)==132,'query child failed or incomplete settings')
    words=struct.unpack('>8I',raw[:32])
    need((words[0],words[1],words[4],words[5])==(0x41535001,6,0,100),'GET settings frame')
    rows=[json.loads(line) for line in diagnostic.splitlines()]
    need(8<=len(rows)<=22 and (len(rows)-6)%2==0 and rows[0]['stage']=='open-intent' and rows[1]['stage']=='open-return' and
         rows[2]['stage']=='get-settings-write-intent' and rows[3]['stage']=='get-settings-write-return' and
         rows[3]['result']=='ok' and rows[3]['raw_count']==32 and rows[3]['count_known']==1 and
         rows[-2]['stage']=='close-intent' and rows[-1]['stage']=='close-return','query diagnostic order')
    total=0
    for i in range(4,len(rows)-2,2):
        need(rows[i]['stage']=='get-settings-read-intent' and rows[i+1]['stage']=='get-settings-read-return' and
             rows[i+1]['result']=='ok' and rows[i+1]['count_known']==1 and 0<=rows[i+1]['raw_count']<=512,'query read result')
        total+=rows[i+1]['raw_count']
    need(total==132 and all(row['native_rc']==0 for row in rows if row['stage'].endswith('-return')) and
         all(rows[-1][k]==1 for k in ('claimed','release_returned','close_returned','exit_returned')) and
         rows[-1]['release_rc']==0,'query cleanup or accounting')
    return dict(header_words=list(words),settings_words=list(struct.unpack('>25I',raw[32:])),
                received_bytes=132,write_calls=1,confirmed_write_bytes=32,read_calls=(len(rows)-6)//2,
                scan_started=False,defaults_sent=False,reset_sent=False,resource_lock_sent=False)


def run(directory,backend_pin,backend_bytes,address):
    u=os.uname()
    need((u.sysname,u.nodename,u.release,u.machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==
         ('Linux','printpi','6.12.109+rpt-rpi-v6','armv6l',0,0,4),'fixed root Pi process')
    need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/','isolated root interpreter')
    directory=Path(directory)
    need(directory.parent==Path('/home/jamie/m1136-driver-builds') and
         re.fullmatch(r'scan-settings-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',directory.name) and
         directory.resolve(strict=True)==directory,'fixed query package')
    need(type(address) is int and 1<=address<=127 and re.fullmatch('[0-9a-f]{64}',backend_pin),'fixed query parameters')
    result=dict(result='query-not-completed',services_restored=False,native_spawned=False,scan_started=False)
    with ExitStack() as stack:
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,fd)
        s=os.fstat(fd);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(1000,1000,0o700),'private query package')
        binary=os.open('scan-settings-query',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd);stack.callback(os.close,binary)
        s=os.fstat(binary);need(stat.S_ISREG(s.st_mode) and
            (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode),s.st_nlink,s.st_size)==(1000,1000,0o500,1,backend_bytes),'query executable metadata')
        need(hashlib.sha256(os.pread(binary,backend_bytes+1,0)).hexdigest()==backend_pin,'query executable pin')
        # Existing directory permanently consumes this package; never adopt it.
        os.mkdir('root-query',0o700,dir_fd=fd);os.fsync(fd)
        root=os.open('root-query',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd);stack.callback(os.close,root)
        journal=os.open('control.jsonl',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root)
        stack.callback(os.close,journal);os.fsync(root)
        def log(event,**facts):
            data=(json.dumps(dict(event=event,**facts),sort_keys=True,separators=(',',':'))+'\n').encode()
            need(len(data)<=32768 and os.write(journal,data)==len(data),'query control journal write');os.fsync(journal)
        original=None;stopped=set();restored=set();child=None
        def states(restoring=False):
            rows=window.snapshot()
            for name,row in rows.items():
                before=original[name]
                need(all(row[k]==before[k] for k in ('LoadState','UnitFileState','Triggers','TriggeredBy')),'unit configuration changed')
                if row['ActiveState']=='active':
                    need(name in restored if restoring else before['ActiveState']=='active' and name not in stopped,
                         'unexpected service activation')
                    if not restoring:need(row['InvocationID']==before['InvocationID'],'unit lifetime changed')
                else:
                    need(row['ActiveState']=='inactive','unit in transition')
                    if not restoring:stopped.add(name)
            return rows
        try:
            original=window.snapshot();status=live.survey()
            need(window.snapshot()==original and status['queue_coverage']=='pinned-cups-2.4.2-valid-active-job-list','live idle bookends')
            log('window-begin',units=original,queue_coverage=status['queue_coverage'],backend_sha256=backend_pin,address=address)
            for name in window.UNITS:
                if states()[name]['ActiveState']=='inactive':continue
                log('stop-intent',unit=name);reply=window.control('stop',name);log('stop-return',unit=name,**reply)
                need(reply==dict(returncode=0,stdout_bytes=0,stderr_bytes=0) and states()[name]['ActiveState']=='inactive','service stop result')
            need(all(r['ActiveState']=='inactive' for r in states().values()),'paused unit set')
            log('paused-census',**issue.device_holders({'device':{'address':address}}))
            out=os.open('native.stdout',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root);stack.callback(os.close,out)
            err=os.open('native.stderr',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root);stack.callback(os.close,err)
            os.fsync(root)
            groups=os.getgrouplist('jamie',1000)
            log('native-spawn-intent',uid=1000,operation=6,request_bytes=32)
            child=subprocess.Popen(('/proc/self/fd/%d'%binary,'--query-settings',str(address)),stdin=subprocess.DEVNULL,
                stdout=out,stderr=err,pass_fds=(binary,),close_fds=True,cwd='/',env=window.ENV,
                user=1000,group=1000,extra_groups=groups)
            result['native_spawned']=True
            try:code=child.wait()
            finally:
                if child.returncode is None:child.wait()
            os.fsync(out);os.fsync(err)
            raw=os.pread(out,4097,0);diagnostic=os.pread(err,65537,0)
            result.update(native_wait=code,native_stdout=base64.b64encode(raw).decode(),native_stderr=base64.b64encode(diagnostic).decode())
            log('native-wait-return',returncode=code,stdout_bytes=len(raw),stderr_bytes=len(diagnostic))
            need(len(raw)<=4096 and len(diagnostic)<=65536,'native evidence bound')
            facts=native_result(raw,diagnostic,code);result['query']=facts
            log('query-complete',**facts)
            need(all(r['ActiveState']=='inactive' for r in states().values()),'service activated during query')
            log('cleanup-census',**issue.device_holders({'device':{'address':address}}))
            for name in window.START_ORDER:
                if original[name]['ActiveState']!='active':continue
                states(restoring=True);log('start-intent',unit=name);restored.add(name)
                if name=='cups.service' and original['cups.socket']['ActiveState']=='active':restored.add('cups.socket')
                reply=window.control('start',name);log('start-return',unit=name,**reply)
                need(reply==dict(returncode=0,stdout_bytes=0,stderr_bytes=0) and
                     states(restoring=True)[name]['ActiveState']=='active','service restore result')
            final=states(restoring=True)
            need(all(final[n]['ActiveState']==original[n]['ActiveState'] for n in window.UNITS),'original active set')
            result.update(result='independent-get-settings-returned',services_restored=True,units=final)
            log('window-finished',result=result['result'],units=final)
        except BaseException as exc:
            if child is not None and child.returncode is None:child.wait()
            result.update(error=type(exc).__name__,reason=str(exc)[:256],units=window.snapshot())
            log('window-stopped',error=result['error'],reason=result['reason'],native_spawned=result['native_spawned'])
        reader=os.open('control.jsonl',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=root);stack.callback(os.close,reader)
        control=os.pread(reader,131073,0)
        need(len(control)<=131072,'control evidence bound')
        result['control']=base64.b64encode(control).decode()
    return result
