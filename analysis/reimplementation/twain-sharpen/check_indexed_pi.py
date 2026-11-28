"""ARMv6 current raw/indexed sharpen streams, synthetic only, append-only logs."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_scan_sharpen import corpus as raw_corpus,MESSAGE as RAW_MESSAGE
from test_scan_sharpen_indexed import corpus as indexed_corpus,MESSAGE as INDEXED_MESSAGE
from check_indexed_host import NATIVE
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('indexed-pi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700);names=['driver_reimplementation/native/'+n for n in NATIVE]+['test_scan_sharpen.c','test_scan_sharpen.py','test_scan_sharpen_indexed.c','test_scan_sharpen_indexed.py'];files={n:(ROOT/n).read_bytes() for n in names}
    for label,make in [('raw',raw_corpus),('indexed',indexed_corpus)]:files[label+'-input.bin'],files[label+'-expected.bin']=make()
    pins={n:pin(b)['sha256'] for n,b in files.items()}
    for n,b in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    constants=dict(FILES={n:base64.b64encode(zlib.compress(b,9)).decode() for n,b in files.items()},PINS=pins,MESSAGES={'raw':RAW_MESSAGE,'indexed':INDEXED_MESSAGE},RUN_NAME='twain-sharpen-'+work.name)
    program=('\n'.join(k+'='+repr(v) for k,v in constants.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,zlib
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);commands=[];artifacts={}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
for n,encoded in FILES.items():
 raw=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(raw)['sha256']==PINS[n];p=work/n;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400)
def run(label,argv,data=None):
 r=subprocess.run(argv,input=data,capture_output=True,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=360);record=dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr));commands.append(record)
 with (work/'commands.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
 assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr[:2000]);return r.stdout
native=work/'driver_reimplementation/native'
for label,stems,source in [('raw',('scan_sharpen',),'test_scan_sharpen.c'),('indexed',('scan_sharpen','scan_sharpen_indexed','scan_indexed'),'test_scan_sharpen_indexed.c')]:
 for opt in ('-O0','-O2'):
  name=label+'-'+opt[1:];binary=work/name;run('compile-'+name,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror',opt,'-I'+str(native),*[str(native/(n+'.c')) for n in stems],source,'-o',str(binary)]);binary.chmod(0o500);assert run(name,[str(binary)])==MESSAGES[label];assert run(name+'-vectors',[str(binary),'--vectors'],(work/(label+'-input.bin')).read_bytes())==(work/(label+'-expected.bin')).read_bytes();raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[name]=dict(**pin(raw),data=base64.b64encode(raw).decode())
assert all(pin((work/n).read_bytes())['sha256']==p for n,p in PINS.items());(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');print(json.dumps(dict(result='PASS-ARMv6-current-raw-and-palette-aware-sharpen',directory=str(work),source_pins=PINS,commands=commands,artifacts=artifacts,raw_padded_cases_per_optimization=12384,indexed_padded_cases_per_optimization=1686,in_place_and_disjoint=True,BW_width_65535_and_tail_bits=True,driver_wiring_complete=False,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='Ordinary uid1000 ARMv6 current raw and palette-aware sharpening O0/O2, 12384 raw plus1686 indexed padded acquired cases per optimization, in-place and disjoint, validation and65535-pixel BW boundary. Synthetic only; no sudo, USB, services, documents, VM or Windows execution.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==4 and len(result['commands'])==12;target=work/'binaries';target.mkdir(mode=0o700)
    for n,p in result['artifacts'].items():raw=base64.b64decode(p.pop('data'),validate=True);assert pin(raw)==p;(target/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes())['sha256']==pins[n] for n in names);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
