"""Collect only the four current uid1000 model ELFs, without executing again."""
from pathlib import Path
import ast,json,sys
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
    result=json.loads((HERE/'pi-model-v2/ssh.stdout').read_text())
    assert result['result']=='PASS-ARMv6-32bit-API-replacement-models'
    assert set(result['artifacts'])=={'launch-O0','launch-O2','factory-O0','factory-O2'}
    work=HERE/'pi-model-v2-collection';work.mkdir(mode=0o700)
    program=('DIRECTORY='+repr(result['directory'])+'\nEXPECTED='+repr(result['artifacts'])+'\n').encode()+br'''
from pathlib import Path
import os,stat,base64,hashlib,json
assert os.getuid()==os.geteuid()==1000
work=Path(DIRECTORY);assert work.parent==Path('/home/jamie/m1136-driver-builds') and work.name.startswith('lm-launch-')
info=work.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and stat.S_IMODE(info.st_mode)==0o700
files={}
for name,pin in EXPECTED.items():
 assert name in ('launch-O0','launch-O2','factory-O0','factory-O2')
 p=work/name;info=p.lstat();assert stat.S_ISREG(info.st_mode) and info.st_uid==1000 and stat.S_IMODE(info.st_mode)==0o500
 data=p.read_bytes();assert len(data)==pin['bytes'] and hashlib.sha256(data).hexdigest()==pin['sha256']
 files[name]=dict(**pin,base64=base64.b64encode(data).decode())
print(json.dumps(dict(result='read-only-four-owned-ELF-collection',files=files,model_executions=0,root_invocations=0,USB_opened=False,services_modified=False)),flush=True)
'''
    ast.parse(program,feature_version=(3,11))
    return exchange(work,program,scope='read-only four current owned ARMv6 model ELF collection as uid1000; no execution, root, USB, service, VM or document changes')
if __name__=='__main__':raise SystemExit(main())
