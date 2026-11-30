"""Run the new caller-driven capture model on Pi, without native/device calls."""
import base64
import datetime
import hashlib
import os
import secrets
from tools.print_pi_first_page_prepare import ROOT,exchange,save

MODULES=('__init__','loader','scanner_settings','scanner_wire','scanner_rows','scanner_session',
         'scanner_transport','scanner_completion','scanner_bridge','scanner_transport_simulation','scanner_capture',
         'scanner_capture_profile')


def main():
    os.umask(0o077)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/scan-usb/capture-model-pi'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    names=tuple('driver_reimplementation/'+name+'.py' for name in MODULES)+('test_scanner_capture.py',)
    files={name:(ROOT/name).read_bytes() for name in names}
    for name,data in files.items():
        path=work/'source'/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(data)
    save(work,'source-pins.json',{name:hashlib.sha256(data).hexdigest() for name,data in files.items()})
    program=('FILES='+repr({name:base64.b64encode(data).decode() for name,data in files.items()})+'\nNAME='+repr('scan-capture-model-'+stamp)+'\n').encode()+b'''
import base64,io,json,os,stat,struct,sys,unittest
from pathlib import Path
assert os.uname().nodename=='printpi' and os.uname().machine=='armv6l' and struct.calcsize('P')==4
assert os.getuid()==os.geteuid()==1000 and sys.flags.isolated and sys.flags.no_site
parent=Path('/home/jamie/m1136-driver-builds');s=parent.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==1000 and not s.st_mode&0o022
work=parent/NAME;work.mkdir(mode=0o700)
for name,text in FILES.items():
 assert name.startswith('driver_reimplementation/') or name=='test_scanner_capture.py'
 path=work/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(base64.b64decode(text,validate=True));path.chmod(0o400)
sys.path.insert(0,str(work));log=io.StringIO()
result=unittest.TextTestRunner(stream=log,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_scanner_capture'))
print(json.dumps(dict(result='capture-model-returned',tests=result.testsRun,success=result.wasSuccessful(),skips=len(result.skipped),
 log=log.getvalue(),native_library_loaded=False,usb_opened=False,root_invocations=0,services_modified=False,scan_started=False),sort_keys=True),flush=True)
raise SystemExit(not result.wasSuccessful() or result.testsRun!=6 or bool(result.skipped))
'''
    return 0 if exchange(work,program,scope='uid1000 Python single-page capture model; six synthetic cases; no native library/root/services/USB/scan')==0 else 1


if __name__=='__main__':raise SystemExit(main())
