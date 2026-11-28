"""Partial checkpoint: owned record controls on ordinary ARMv6, no device I/O."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_scan_edit_order import corpus,STEMS,MESSAGE
def sha(raw):return hashlib.sha256(raw).hexdigest()
def main():
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=HERE/('records-pi-'+stamp);work.mkdir(mode=0o700)
    names=['driver_reimplementation/native/'+n for n in ('twain_core.h','twain_core.c','twain_scan_settings.h','twain_scan_settings.c','twain_dib.h','twain_dib.c','twain_file.h','twain_file.c','twain_palette.h','scan_orientation.h','scan_orientation.c','scan_edit_order.h')]+['test_scan_edit_order.c']
    files={name:(ROOT/name).read_bytes() for name in names};data,expected=corpus();files.update({'input.bin':data,'expected.bin':expected});pins={name:sha(raw) for name,raw in files.items()}
    for name,raw in files.items():
        p=work/'sources'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n')
    program=('FILES='+repr({n:base64.b64encode(raw).decode() for n,raw in files.items()})+'\nSTEMS='+repr(STEMS)+'\nMESSAGE='+repr(MESSAGE)+'\nRUN_NAME='+repr('twain-records-'+stamp)+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
for name,encoded in FILES.items():
 p=work/name;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);raw=base64.b64decode(encoded,validate=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400);pins[name]=hashlib.sha256(raw).hexdigest()
def run(label,argv,data=None):
 r=subprocess.run(argv,cwd=work,input=data,capture_output=True,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=240)
 commands.append(dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr)))
 (work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
 assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr[:2000]);return r.stdout
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-I'+str(native)]
for opt in ('-O0','-O2'):
 label='records-'+opt[1:];binary=work/label
 run('compile-'+label,base+[opt,*[str(native/(n+'.c')) for n in STEMS],'test_scan_edit_order.c','-o',str(binary)]);binary.chmod(0o500)
 assert run(label,[str(binary)])==MESSAGE
 assert run(label+'-vectors',[str(binary),'--vectors'],(work/'input.bin').read_bytes())==(work/'expected.bin').read_bytes()
 raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
 artifacts[label]=dict(**pin(raw),data=base64.b64encode(raw).decode())
assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-owned-records-partial-checkpoint',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,original_get_clear_append_cases=1001,groups_per_build=6,builds=2,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,preview_color_edits_connected=False,final_color_edits_connected=False,stage_complete=False,driver_complete=False)),flush=True)
'''
    ast.parse(program,feature_version=(3,11))
    rc=exchange(work,program,scope='Ordinary uid1000 ARMv6 O0/O2 builds and synthetic owned-edit record/lifecycle tests: 1001 original get/clear/append vectors and six groups each. No sudo, USB, services, documents, VM or Windows execution. Partial checkpoint only.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==6 and len(result['artifacts'])==2
    target=work/'binaries';target.mkdir(mode=0o700)
    for name,item in result['artifacts'].items():
        raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and sha(raw)==item['sha256'];(target/name).write_bytes(raw)
    for name in names:assert sha((ROOT/name).read_bytes())==pins[name],name
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
