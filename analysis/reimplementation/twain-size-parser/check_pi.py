"""Ordinary uid1000 ARMv6 parser O0/O2; no hardware or service access."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_twain_number import corpus,MESSAGE
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('pi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    names=json.loads((HERE/'baseline.json').read_bytes())['new_sources']+['driver_reimplementation/native/twain_core.h'];files={n:(ROOT/n).read_bytes() for n in names};files['input.bin'],files['expected.bin']=corpus();pins={n:pin(raw)['sha256'] for n,raw in files.items()}
    for n,raw in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    values=dict(FILES={n:base64.b64encode(zlib.compress(raw,9)).decode() for n,raw in files.items()},PINS=pins,MESSAGE=MESSAGE,RUN_NAME='twain-size-parser-'+work.name)
    program=('\n'.join(k+'='+repr(v) for k,v in values.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,time,zlib
start=time.monotonic();assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');s=parent.lstat();assert stat.S_ISDIR(s.st_mode) and (s.st_uid,s.st_gid)==(1000,1000) and not s.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);commands=[];artifacts={}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
for n,encoded in FILES.items():
 raw=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(raw)['sha256']==PINS[n];p=work/n;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400)
def run(label,argv,data=None):
 r=subprocess.run(argv,input=data,capture_output=True,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=900);record=dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr));commands.append(record)
 with (work/'commands.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
 assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr[:2000]);return r.stdout
native=work/'driver_reimplementation/native'
for opt in ('-O0','-O2'):
 name='number-'+opt[1:];binary=work/name
 run('compile-'+name,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror',opt,'-I'+str(native),str(native/'twain_number.c'),'test_twain_number.c','-o',str(binary)])
 binary.chmod(0o500);raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[name]=dict(**pin(raw),data=base64.b64encode(raw).decode())
 assert run(name,[str(binary)])==MESSAGE
 assert run(name+'-vectors',[str(binary),'--vectors'],(work/'input.bin').read_bytes())==(work/'expected.bin').read_bytes()
assert all(pin((work/n).read_bytes())['sha256']==wanted for n,wanted in PINS.items());(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
print(json.dumps(dict(result='PASS-ARMv6-legacy-UTF16-number-parser',directory=str(work),source_pins=PINS,commands=commands,artifacts=artifacts,original_number_cases_per_optimization=9202,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False,seconds=time.monotonic()-start)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='User-authorized ordinary uid1000 ARMv6 O0/O2 legacy Size-field UTF16 number conversion against9202 original CRT reference values; Unicode classifier is a synthetic fixture. No sudo, USB/scanner START, services, documents or VM actions.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==2;target=work/'binaries';target.mkdir(mode=0o700)
    for n,item in result['artifacts'].items():raw=base64.b64decode(item.pop('data'),validate=True);assert pin(raw)==item;(target/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes())['sha256']==pins[n] for n in names);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
