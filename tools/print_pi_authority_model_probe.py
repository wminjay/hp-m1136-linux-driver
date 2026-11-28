"""One ordinary Pi run: Linux32 authority model and owned-temp rename checks."""
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import resource
import secrets

from tools.print_pi_first_page_prepare import ROOT,exchange,save

PYTHON=('tools.test_print_authority_linux_model','tools.test_print_first_page_renew','tools.test_print_first_page_provision',
    'tools.print_first_page_renew','tools.print_first_page_provision','driver_reimplementation.print_first_page_registry',
    'driver_reimplementation.print_first_page_authority')
NAMES=tuple(n.replace('.','/')+'.py' for n in PYTHON)+(
    'driver_reimplementation/native/print_first_page_authority.c','driver_reimplementation/native/print_first_page_authority.h',
    'driver_reimplementation/native/print_sha256.h','tools/test_print_authority_linux_model.c','tools/fixtures/print-parent-d.stat')
PARENT='analysis/reimplementation/print-usb/first-page-execution/20261126-023634-0c7977/received/registry/'
ADMIN='analysis/reimplementation/print-usb/first-page-window-receipt/20261126-024920-716d60/received/'
FIXTURES=tuple(PARENT+n for n in ('parent.once','parent.control','admission.intent'))+tuple(ADMIN+n for n in ('registry.id','approval','window.once'))

REMOTE=r'''
import base64,io,json,os,resource,stat,struct,sys,unittest
from pathlib import Path
def need(v,s):
 if not v:raise ValueError(s)
u=os.uname();need((u.nodename,u.machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4),'ordinary ARM32 host')
need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/','isolated interpreter')
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
parent=Path('/home/jamie/m1136-driver-builds');need(parent.resolve(strict=True)==parent and parent.stat().st_uid==1000 and not parent.stat().st_mode&0o022,'private build parent')
work=parent/RUN_NAME;work.mkdir(mode=0o700)
for n,v in FILES.items():
 need(not n.startswith('/') and '..' not in Path(n).parts,'relative source/fixture');p=work/n;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);p.write_bytes(base64.b64decode(v,validate=True))
sys.path.insert(0,str(work))
log=io.StringIO();suite=unittest.defaultTestLoader.loadTestsFromNames(('tools.test_print_authority_linux_model','tools.test_print_first_page_renew'))
tested=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
(work/'tests.txt').write_text(log.getvalue())
print(json.dumps(dict(stage='tests-returned',tests=tested.testsRun,success=tested.wasSuccessful(),skipped=len(tested.skipped),log=log.getvalue()),sort_keys=True),flush=True)
need(tested.wasSuccessful() and not tested.skipped,'Linux32 tests failed')
from tools.test_print_authority_linux_model import LinuxAuthorityModel
model=json.loads(LinuxAuthorityModel.last_model_output)
need(model['profile']=='linux32-full-authority-syscall-model' and model['positive_cases']==3 and model['authority_os_file_calls']==0,'full Linux model result')
print(json.dumps(dict(stage='complete',model=model,root_invocations=0,real_registry_modified=False,services_modified=False,usb_opened=False),sort_keys=True),flush=True)
'''


def main():
    os.umask(0o077);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/print-usb/authority-model-pi'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    files={n:(ROOT/n).read_bytes() for n in (*NAMES,*FIXTURES)}
    for n,b in files.items():
        p=work/'source'/n;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);p.write_bytes(b)
    save(work,'source-pins.json',{n:hashlib.sha256(b).hexdigest() for n,b in files.items()})
    program=('FILES='+repr({n:base64.b64encode(b).decode() for n,b in files.items()})+'\nRUN_NAME='+repr('authority-model-'+stamp)+'\n').encode()+REMOTE.encode()
    return 0 if exchange(work,program,scope='ordinary ARM32 full authority syscall model and no-replace on owned temp files; no real registry/root/service/USB')==0 else 1


if __name__=='__main__':raise SystemExit(main())
