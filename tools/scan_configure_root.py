"""Sealed one-shot configuration maintenance, with an ordinary-user capture child.

No firmware/reset/defaults, unknown-result retry or queue changes. The fixed package is supplied by the authorized caller. The child profile
prohibits START and does not acquire an original image.
Existing root status/control helpers are loaded from sealed memory sources.
"""
from contextlib import ExitStack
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
from tools import scan_configure_package as package
from tools import scan_configure_verify as verifier
from tools import scan_capture_package as capture_package
from driver_reimplementation.scanner_capture_profile import CONFIGURATIONS_1200, RGB_1200, STRIP_CONFIGURATIONS_1200


def run(directory,package_pin):
    need=package.need
    need((os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==
         ('printpi','armv6l',0,0,4),'fixed root Pi process')
    need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/','isolated root process')
    reviewed=package.verify(directory,package_pin);p=reviewed['plan'];path=Path(directory)
    need(type(p['address']) is int and 1<=p['address']<=127 and
         re.fullmatch('scan-config-run-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',p['output_name']),'fixed capture parameters')
    output=path.parent/p['output_name'];need(not output.exists() and not output.is_symlink(),'new output required')
    result=dict(result='scan-config-window-not-completed',services_restored=False,child_spawned=False,scan_started=False)
    with ExitStack() as stack:
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,fd)
        # O_EXCL directory creation consumes the package before maintenance.
        os.mkdir('root-control',0o700,dir_fd=fd);os.fsync(fd)
        root=os.open('root-control',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd);stack.callback(os.close,root)
        s=os.fstat(root);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(0,0,0o700),'root control directory')
        logfd=os.open('events.jsonl',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root);stack.callback(os.close,logfd)
        os.fsync(root);sequence=0
        def log(event,**facts):
            nonlocal sequence
            data=package.encoded(dict(sequence=sequence,event=event,**facts))
            need(len(data)<=32768 and sequence<96 and os.write(logfd,data)==len(data),'root event write')
            os.fsync(logfd);sequence+=1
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
                    need(row['ActiveState']=='inactive','unit transition')
                    if not restoring:stopped.add(name)
            return rows
        try:
            original=window.snapshot()
            scanner_inactive=p['capture'].get('profile') is not None and original['airsaned.service']['ActiveState']=='inactive'
            status=live.survey(scanner_inactive=True) if scanner_inactive else live.survey()
            need(window.snapshot()==original and status['queue_coverage']=='pinned-cups-2.4.2-valid-active-job-list','live idle bookends')
            log('window-begin',package_sha256=package_pin,units=original,configuration_only=True,
                queue_coverage=status['queue_coverage'],output=str(output))
            for name in window.UNITS:
                if states()[name]['ActiveState']=='inactive':continue
                log('stop-intent',unit=name);reply=window.control('stop',name);log('stop-return',unit=name,**reply)
                need(reply==dict(returncode=0,stdout_bytes=0,stderr_bytes=0) and states()[name]['ActiveState']=='inactive','service stop')
            need(all(row['ActiveState']=='inactive' for row in states().values()),'paused units')
            profile=p['capture'].get('profile')
            rgb=profile==RGB_1200.configuration
            strip=profile in STRIP_CONFIGURATIONS_1200
            exact=profile in CONFIGURATIONS_1200
            paused=issue.device_holders({'device':{'address':p['address']}},scanner=True)
            boot=capture_package.kernel_boot_id() if exact else None
            log('paused-census',**paused,**({'boot_id':boot} if strip else {}))
            package.verify(directory,package_pin,allow_control=True)
            args=['--template',str(path/'template.bin'),'--template-sha256',p['capture']['template_sha256'],
                  '--library',str(path/'libscan_usb_linux.so'),'--library-sha256',p['library_sha256'],
                  '--address',str(p['address']),'--output',str(output),
                  '--roi',*map(str,p['capture']['rect']),*package.configuration_arguments(p['capture']),'--execute']
            program='import sys;sys.path.insert(0,'+repr(str(path))+');from tools.scan_configure_once import main;raise SystemExit(main('+repr(args)+'))'
            out=os.open('child.stdout',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root);stack.callback(os.close,out)
            err=os.open('child.stderr',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root);stack.callback(os.close,err)
            os.fsync(root);log('child-spawn-intent',uid=1000,address=p['address'])
            child=subprocess.Popen(('/usr/bin/python3.11','-I','-S','-B','-c',program),stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                close_fds=True,cwd='/',env=window.ENV,user=1000,group=1000,extra_groups=os.getgrouplist('jamie',1000))
            result['child_spawned']=True
            try:code=child.wait()
            finally:
                if child.returncode is None:child.wait()
            os.fsync(out);os.fsync(err);stdout=os.pread(out,65537,0);stderr=os.pread(err,65537,0)
            log('child-wait-return',returncode=code,stdout_bytes=len(stdout),stderr_bytes=len(stderr));result['child_wait']=code
            need(len(stdout)<=65536 and len(stderr)<=65536,'bounded child receipt')
            result['child_stdout_sha256']=hashlib.sha256(stdout).hexdigest()
            checked=verifier.verify(output,stdout,stderr,code,p['capture'])
            package.verify(directory,package_pin,allow_control=True)
            need(all(row['ActiveState']=='inactive' for row in states().values()),'service activated during capture')
            log('known-child-cleanup',**checked)
            cleanup=issue.device_holders({'device':{'address':p['address']}},scanner=True)
            cleanup_boot=capture_package.kernel_boot_id() if exact else None
            log('cleanup-census',**cleanup,**({'boot_id':cleanup_boot} if strip else {}))
            need(issue.same_scan_connection(paused,cleanup),'same USB connection throughout configuration')
            if exact:
                need(boot==cleanup_boot,'same boot throughout configuration')
            for name in window.START_ORDER:
                if original[name]['ActiveState']!='active':continue
                states(restoring=True);log('start-intent',unit=name);restored.add(name)
                if name=='cups.service' and original['cups.socket']['ActiveState']=='active':restored.add('cups.socket')
                reply=window.control('start',name);log('start-return',unit=name,**reply)
                need(reply==dict(returncode=0,stdout_bytes=0,stderr_bytes=0) and
                     states(restoring=True)[name]['ActiveState']=='active','service restore')
            final=states(restoring=True);need(all(final[n]['ActiveState']==original[n]['ActiveState'] for n in window.UNITS),'original active set')
            result.update(result=package.restored_result(profile,checked,code),services_restored=True,
                          verification=checked,output=str(output),units=final)
            log('window-finished',verification=checked,units=final)
            if package.may_issue_capture_grant(profile) and checked['set_acknowledged'] and checked['protocol_released']:
                if rgb:
                    leaf=package.RGB_QUALIFICATION_FILE
                    receipt=package.rgb_qualification(boot,p['address'],cleanup['node_identity'],p['library_sha256'],
                                                      p['capture'],package_pin,checked)
                else:
                    leaf=capture_package.QUALIFICATION_FILE
                    receipt=capture_package.qualification(boot,p['address'],cleanup['node_identity'],p['library_sha256'],p['capture'])
                qualified=os.open(leaf,
                    os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o400,dir_fd=root)
                try:
                    need(os.write(qualified,receipt)==len(receipt),'durable qualification write')
                    os.fsync(qualified)
                    os.fsync(root)
                except BaseException:
                    os.unlink(leaf,dir_fd=root)
                    os.fsync(root)
                    raise
                finally:os.close(qualified)
                if rgb:
                    result['rgb_configuration_receipt']={'directory':path.name,'file':leaf,
                                                         'sha256':hashlib.sha256(receipt).hexdigest()}
                else:
                    result['qualified_by']=path.name
        except BaseException as exc:
            if child is not None and child.returncode is None:child.wait()
            result.update(result='scan-config-window-not-completed',error=type(exc).__name__,reason=str(exc)[:256])
            try:result['units']=window.snapshot()
            except BaseException as status_exc:result['unit_status_error']=type(status_exc).__name__
            log('window-stopped',error=result['error'],reason=result['reason'],child_spawned=result['child_spawned'])
    return result
