"""Retest only the strengthened timeout harness; production inputs unchanged."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,runpy,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 previous=json.loads((HERE/'pi-native/ssh-result.json').read_bytes());assert previous['ssh_wait']==0
 work=HERE/'pi-unit-timing';work.mkdir(mode=0o700);src=runpy.run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES'];names=['driver_reimplementation/native/'+n for n in src]+['test_twain_async.c'];files={};pins={}
 for name in names:
  raw=(ROOT/name).read_bytes();target=work/'sources'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw);files[name]=base64.b64encode(raw).decode();pins[name]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');main_pins=json.loads((HERE/'pi-native/source-pins.json').read_bytes());change=json.loads((HERE/'timeout-test-timing-change.json').read_bytes());assert main_pins['test_twain_async.c']==change['before_sha256'] and pins['test_twain_async.c']==change['after_sha256']
 for name in pins:
  if name!='test_twain_async.c':assert pins[name]==main_pins[name],name
 cases=runpy.run_path(str(ROOT/'test_twain_async.py'))['CASES'];name='twain-async-timing-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nCASES='+repr(cases)+'\nRUN_NAME='+repr(name)+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,time
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022;work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={}
for name,data in FILES.items():
 raw=base64.b64decode(data,validate=True);target=work/name;assert target.resolve().is_relative_to(work.resolve());target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with target.open('xb') as f:f.write(raw)
 target.chmod(0o400);pins[name]=hashlib.sha256(raw).hexdigest()
def run(label,args):
 begin=time.monotonic();r=subprocess.run(args,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90);row=dict(label=label,args=args,wait=r.returncode,seconds=time.monotonic()-begin)
 for name in ('stdout','stderr'):
  raw=getattr(r,name);(work/(label+'.'+name)).write_bytes(raw);row[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10));assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode());return r.stdout
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-pthread','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)];stems=['twain_core','twain_scan_settings','twain_dib','twain_file','twain_async_win32']
for opt in ('-O0','-O2'):
 name='async-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt,*[str(native/(stem+'.c')) for stem in stems],'test_twain_async.c','-o',str(binary)]);binary.chmod(0o500)
 for case in CASES:assert run('execute-'+name+'-'+case,[str(binary),case])==(case+' async capture passed; real pthread, synthetic provider'+chr(10)).encode()
 raw=binary.read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40;artifacts[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
assert all(hashlib.sha256((work/name).read_bytes()).hexdigest()==pin for name,pin in pins.items())
print(json.dumps(dict(result='PASS-current-timeout-harness-22-real-thread-cases-O0-O2',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,unit_cases=len(CASES),unit_builds=2,uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 O0/O2 repeat22 real pthread cases for strengthened terminal-wait harness only; all production C/headers unchanged. No sudo, USB/GDI/services/documents/Windows or VM actions.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==46;target=work/'binaries';target.mkdir(mode=0o700)
 for name,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];path=target/name;path.write_bytes(raw);path.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')}));return 0
if __name__=='__main__':raise SystemExit(main())
