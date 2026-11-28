"""Ordinary-user tests only; never BEGIN, sudo, formal reservation or USB.

The runner supplies an exact fixed source/fixture allowlist. Models use private
temporary roots; the formal registry is borrowed read-only before and after.
One real inert owned child checks pidfd exit observation on this Pi kernel.
"""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import resource
import select
import stat
import subprocess
import sys
import unittest


def need(value,why):
    if not value:raise ValueError(why)


u=os.uname()
need((u.sysname,u.nodename,u.release,u.machine,os.getuid(),os.geteuid())==
     ('Linux','printpi','6.12.109+rpt-rpi-v6','armv6l',1000,1000),'ordinary test host')
need(os.getcwd()=='/' and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode,'isolated interpreter')
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
parent=Path('/home/jamie/m1136-driver-builds');s=parent.lstat()
need(parent.resolve(strict=True)==parent and stat.S_ISDIR(s.st_mode) and s.st_uid==1000 and not s.st_mode&0o022,'test parent')
need(re.fullmatch('first-page-control-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',RUN_NAME),'new test namespace')
work=parent/RUN_NAME;work.mkdir(mode=0o700)
need(set(FILES)==set(ALLOWED_FILES) and len(FILES)<=64,'fixed source/fixture inventory')
for name,raw in FILES.items():
    need(not name.startswith('/') and '..' not in Path(name).parts,'relative fixture')
    path=work/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(base64.b64decode(raw,validate=True))
sys.path.insert(0,str(work))
from tools import print_first_page_window as window
from driver_reimplementation.print_first_page_registry import open_first_page_registry


def registry():
    with open_first_page_registry() as (fd,check):
        check();s=os.fstat(fd);names=sorted(os.listdir(fd));check()
        need(not names,'formal attempt was already consumed; no test reservation allowed')
    anchor=Path('/var/lib/m1136-first-page')
    need(not any(os.path.lexists(anchor/name) for name in ('approval','window.once')),'formal administrative name already consumed')
    return dict(dev=s.st_dev,ino=s.st_ino,entries=names,approval_present=False,window_present=False)


before=window.snapshot();reg_before=registry()
log=io.StringIO()
suite=unittest.defaultTestLoader.loadTestsFromNames(MODULES)
result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
(work/'model-tests.txt').write_text(log.getvalue())
need(result.wasSuccessful(),log.getvalue())
print(json.dumps(dict(stage='model-tests-returned',tests=result.testsRun,success=True),sort_keys=True),flush=True)

# No project/backend image: a stdlib-only child blocks on its own stdin. The
# parent keeps Popen and the pidfd, closes stdin once and waits without signals.
child=None;pidfd=None;wait=None;stdin_closed=False
try:
    child=subprocess.Popen(('/usr/bin/python3.11','-I','-S','-B','-c','import sys;sys.stdin.buffer.read(1)'),
        stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,close_fds=True,cwd='/',
        env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
    pidfd=os.pidfd_open(child.pid,0);poller=select.poll();poller.register(pidfd,select.POLLIN)
    need(not poller.poll(0),'inert child exited before EOF')
    stdin_closed=True;child.stdin.close();wait=child.wait();events=poller.poll(0)
    need(wait==0 and len(events)==1 and events[0][0]==pidfd and events[0][1] and
         not events[0][1]&~(select.POLLIN|select.POLLHUP),'pidfd did not observe known exit')
    exit_flags=events[0][1]
finally:
    errors=[]
    if child is not None:
        if not stdin_closed:
            stdin_closed=True
            try:child.stdin.close()
            except BaseException as exc:errors.append(type(exc).__name__)
        if wait is None:
            try:wait=child.wait()
            except BaseException as exc:errors.append(type(exc).__name__)
    if pidfd is not None:
        fd=pidfd;pidfd=None
        try:os.close(fd)
        except BaseException as exc:errors.append(type(exc).__name__)
    need(not errors,'inert child cleanup uncertain')

after=window.snapshot();reg_after=registry()
need(before==after and reg_before==reg_after,'unit/registry bookends changed')
assessment=dict(stage='complete',tests=result.testsRun,model_tests_passed=True,inert_child_wait=wait,
    pidfd_exit_flags=exit_flags,units=after,registry=reg_after,unit_bookends_match=True,registry_bookends_match=True,
    model_service_calls_only=True,root_invocations=0,services_modified=False,real_backend_executions=0,
    real_decision_bytes=0,formal_approval_issued=False,usb_opened=False,paper_verified=False)
(work/'assessment.json').write_text(json.dumps(assessment,indent=2)+'\n')
print(json.dumps(assessment,sort_keys=True),flush=True)
