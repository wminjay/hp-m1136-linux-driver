"""Sealed one-shot scan maintenance, with an ordinary-user capture child.

No firmware/reset/defaults, unknown-result retry or queue changes. The fixed
package and current source information are supplied by the authorized caller.
Existing root status/control helpers are loaded from sealed memory sources.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import time

from tools import print_first_page_window as window
from tools import print_first_page_live_status as live
from tools import print_first_page_issue as issue
from tools import scan_capture_package as package
from tools import scan_capture_verify as verifier
from tools import m1136_idle_observation as idle
from driver_reimplementation import scanner_capture_profile as full_platen


def exit_status(result):
    """Report success only after a complete image and a restored window."""
    if result['result']!='scan-window-finished' or result['services_restored'] is not True:
        return 2
    classification=result['verification']['classification']
    child_status=result.get('child_wait')
    if classification=='known-scan-normal' and child_status==0:
        return 0
    if classification=='known-scan-cancelled' and child_status==130:
        return 130
    return 2


def current_boot_id():
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-', '')
    package.need(re.fullmatch('[0-9a-f]{32}', boot) is not None, 'kernel boot identity')
    return boot


def post_idle_receipt(directory,address):
    fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        s=os.fstat(fd)
        package.need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(0,0,0o700),'root idle observation directory')
        before, after = (json.loads(package.read(fd,name,4096,0o600,owner=0))
                         for name in ('before.json','after.json'))
    finally:
        os.close(fd)
    live_sample=idle.sample()
    comparison=idle.compare(before,after,live=live_sample)
    package.need(comparison['usb_address']==address,'idle observation must match the prepared USB address')
    return dict(before=before,after=after,live=live_sample,comparison=comparison)


def run(directory,package_pin,source_kind):
    need=package.need
    need((os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==
         ('printpi','armv6l',0,0,4),'fixed root Pi process')
    need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/','isolated root process')
    need(source_kind in ('non-sensitive','empty'),'current non-sensitive source information required')
    reviewed=package.verify(directory,package_pin);p=reviewed['plan'];path=Path(directory)
    capture=p['capture']
    rgb=package.rgb_qualification_reference(p)
    idle_directory=None
    if 'idle_observation' in p:
        idle_directory=package.idle_observation_path(p['idle_observation'],capture)
        post_idle_receipt(idle_directory,p['address'])
    roi_1200=bool(rgb) or full_platen.capture_1200_selected(capture.get('profile'),capture['mode'],
                                                           capture['resolution_dpi'],capture['rect'])
    need(type(p['address']) is int and 1<=p['address']<=127 and
         p['capture']['mode'] in ('Gray8','RGB8') and type(p['capture']['resolution_dpi']) is int and
         (p['capture']['resolution_dpi'] in (75,150,300,600) or roi_1200) and
         re.fullmatch('scan-capture-run-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',p['output_name']),'fixed capture parameters')
    output=path.parent/p['output_name'];need(not output.exists() and not output.is_symlink(),'new output required')
    if not roi_1200 and full_platen.selected(capture.get('profile'),capture['mode'],capture['resolution_dpi'],capture['rect']):
        full_platen.require_capture_space(output.parent)
    result=dict(result='scan-window-not-completed',services_restored=False,child_spawned=False,source_kind_declared=source_kind)
    with ExitStack() as stack:
        receipt_fd=None
        if roi_1200:
            config=path.parent/package.configuration_reference(p.get('qualified_by'))
            config_fd=os.open(config,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,config_fd)
            qualified=os.open('root-control',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=config_fd)
            stack.callback(os.close,qualified)
            s=os.fstat(qualified)
            need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(0,0,0o700),'root configuration control directory')
            leaf=package.RGB_QUALIFICATION_FILE if rgb else package.QUALIFICATION_FILE
            receipt_fd=os.open(leaf,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=qualified)
            stack.callback(os.close,receipt_fd)
            node=package.usb_node_identity(p['address'])
            if rgb:
                need(package.RGB_CONSUMPTION_FILE not in os.listdir(qualified),'RGB qualification already consumed')
                receipt=package.require_rgb_qualification(receipt_fd,rgb[1],current_boot_id(),p['address'],node,
                                                          p['library_sha256'],capture)
                port=package.rgb_port_from_proof(qualified,receipt,capture)
            else:
                package.require_qualification(receipt_fd,current_boot_id(),p['address'],node,p['library_sha256'],capture)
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
        original=None;stopped=set();restored=set();child=None;paused=None
        stop_attempted=False;spawn_attempted=False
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
        def restore_services(before_spawn=False):
            if before_spawn:
                # A failed stop can affect its dependents before its return.
                # Observe the actual state and leave untouched invocations running.
                for name,row in window.snapshot().items():
                    if row['ActiveState']=='active':
                        need(original[name]['ActiveState']=='active' and
                             row['InvocationID']==original[name]['InvocationID'],
                             'service lifetime changed before scan launch')
                        restored.add(name)
            for name in window.START_ORDER:
                if original[name]['ActiveState']!='active' or states(restoring=True)[name]['ActiveState']=='active':
                    continue
                log('start-intent',unit=name);restored.add(name)
                if name=='cups.service' and original['cups.socket']['ActiveState']=='active':restored.add('cups.socket')
                reply=window.control('start',name);log('start-return',unit=name,**reply)
                need(reply==dict(returncode=0,stdout_bytes=0,stderr_bytes=0) and
                     states(restoring=True)[name]['ActiveState']=='active','service restore')
            final=states(restoring=True)
            need(all(final[n]['ActiveState']==original[n]['ActiveState'] for n in window.UNITS),'original active set')
            return final
        try:
            original=window.snapshot()
            status=live.survey(scanner_inactive=original['airsaned.service']['ActiveState']=='inactive')
            need(window.snapshot()==original and status['queue_coverage']=='pinned-cups-2.4.2-valid-active-job-list','live idle bookends')
            log('window-begin',package_sha256=package_pin,units=original,source_kind_declared=source_kind,
                queue_coverage=status['queue_coverage'],output=str(output))
            for name in window.UNITS:
                if states()[name]['ActiveState']=='inactive':continue
                log('stop-intent',unit=name);stop_attempted=True
                reply=window.control('stop',name);log('stop-return',unit=name,**reply)
                need(reply==dict(returncode=0,stdout_bytes=0,stderr_bytes=0) and states()[name]['ActiveState']=='inactive','service stop')
            need(all(row['ActiveState']=='inactive' for row in states().values()),'paused units')
            paused=issue.device_holders({'device':{'address':p['address']}},scanner=True)
            log('paused-census',**paused)
            package.verify(directory,package_pin,allow_control=True)
            args=['--template',str(path/'template.bin'),'--template-sha256',p['capture']['template_sha256'],
                  '--library',str(path/'libscan_usb_linux.so'),'--library-sha256',p['library_sha256'],
                  '--address',str(p['address']),'--output',str(output),'--source-kind',source_kind,
                  '--roi',*map(str,p['capture']['rect']),'--execute']
            if p['capture']['mode']=='RGB8':args.extend(('--mode','RGB8'))
            if p['capture']['resolution_dpi']!=150:args.extend(('--dpi',str(p['capture']['resolution_dpi'])))
            if p['capture'].get('profile') is not None:args.extend(('--profile',p['capture']['profile']))
            lease=Path('/var/lib/m1136-independent/usb.lease')
            if roi_1200 or lease.exists():args.extend(('--device-lock',str(lease)))
            child_fds=()
            if rgb:
                package.require_rgb_qualification(receipt_fd,rgb[1],current_boot_id(),p['address'],paused['node_identity'],
                                                  p['library_sha256'],capture)
                need(tuple(paused['scan_port_identity'])==port,'qualified RGB physical USB port changed')
                consumed_fd=package.consume_rgb_qualification(qualified,rgb[1],package_pin,port)
                stack.callback(os.close,consumed_fd)
                args.extend(('--qualification-fd',str(receipt_fd),'--rgb-consumption-fd',str(consumed_fd),
                             '--rgb-qualification-sha256',rgb[1],'--rgb-capture-package-sha256',package_pin))
                child_fds=(receipt_fd,consumed_fd)
                log('rgb-configuration-consumed',qualified_by=rgb[0],qualification_sha256=rgb[1],port_identity=port)
            elif roi_1200:
                package.require_qualification(receipt_fd,current_boot_id(),p['address'],paused['node_identity'],
                                              p['library_sha256'],capture)
                args.extend(('--qualification-fd',str(receipt_fd)))
                child_fds=(receipt_fd,)
            for option,name in (('--expected-width','expected_width'),('--expected-rows','expected_rows')):
                if p['capture'][name] is not None:args.extend((option,str(p['capture'][name])))
            program='import sys;sys.path.insert(0,'+repr(str(path))+');from tools.scan_capture_once import main;raise SystemExit(main('+repr(args)+'))'
            out=os.open('child.stdout',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root);stack.callback(os.close,out)
            err=os.open('child.stderr',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=root);stack.callback(os.close,err)
            boot_id=current_boot_id()
            if roi_1200 and not rgb:
                os.mkdir('scan-1200-capture-consumed',0o700,dir_fd=qualified);os.fsync(qualified)
                log('configuration-qualified',qualified_by=p['qualified_by'],boot_id=boot_id,node_identity=paused['node_identity'])
            os.fsync(root)
            if idle_directory is not None:
                result['post_idle']=post_idle_receipt(idle_directory,p['address'])
                log('post-idle-confirmed',**result['post_idle'])
            log('child-spawn-intent',uid=1000,address=p['address'],boot_id=boot_id,
                monotonic_usec=time.monotonic_ns()//1000)
            spawn_attempted=True
            child=subprocess.Popen(('/usr/bin/python3.11','-I','-S','-B','-c',program),stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                close_fds=True,pass_fds=child_fds,cwd='/',env=window.ENV,user=1000,group=1000,extra_groups=os.getgrouplist('jamie',1000))
            result['child_spawned']=True
            try:code=child.wait()
            finally:
                if child.returncode is None:child.wait()
            os.fsync(out);os.fsync(err);stdout=os.pread(out,65537,0);stderr=os.pread(err,65537,0)
            log('child-wait-return',returncode=code,stdout_bytes=len(stdout),stderr_bytes=len(stderr),
                monotonic_usec=time.monotonic_ns()//1000)
            result['child_wait']=code
            need(len(stdout)<=65536 and len(stderr)<=65536,'bounded child receipt')
            result['child_stdout_sha256']=__import__('hashlib').sha256(stdout).hexdigest()
            checked=verifier.verify(output,stdout,stderr,code,p['capture'])
            need(json.loads(stdout)['source_kind_declared']==source_kind,'source information binding')
            package.verify(directory,package_pin,allow_control=True)
            need(all(row['ActiveState']=='inactive' for row in states().values()),'service activated during capture')
            log('known-child-cleanup',**checked)
            cleanup=issue.device_holders({'device':{'address':p['address']}},scanner=True)
            log('cleanup-census',**cleanup)
            need(issue.same_scan_connection(paused,cleanup),'same USB connection throughout capture')
            if roi_1200:
                need(boot_id==current_boot_id(),'same boot throughout 1200 dpi capture')
            final=restore_services()
            result['services_restored']=True
            log('window-finished',verification=checked,units=final)
            result.update(result='scan-window-finished',verification=checked,output=str(output),units=final)
        except BaseException as exc:
            if child is not None and child.returncode is None:child.wait()
            result.update(error=type(exc).__name__,reason=str(exc)[:256])
            if stop_attempted and not spawn_attempted:
                try:
                    if rgb:
                        rollback=issue.device_holders({'device':{'address':p['address']}},scanner=True)
                        need(rollback['node_identity'][:3]==tuple(receipt['node_identity'][:3]) and
                             tuple(rollback['scan_port_identity'])==port and
                             (paused is None or issue.same_scan_connection(paused,rollback)),
                             'confirmed qualified RGB connection required before pre-spawn restore')
                        log('pre-spawn-rgb-cleanup-census',**rollback)
                    final=restore_services(before_spawn=True)
                    result['services_restored']=True
                    log('pre-spawn-services-restored',units=final)
                except BaseException as restore_exc:
                    result['restore_error']=str(restore_exc)[:256]
            try:result['units']=window.snapshot()
            except BaseException as status_exc:result['unit_status_error']=type(status_exc).__name__
            log('window-stopped',error=result['error'],reason=result['reason'],child_spawned=result['child_spawned'])
    return result
