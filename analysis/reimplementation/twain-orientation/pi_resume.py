"""Resume a terminal GCC warning failure using unchanged successful objects."""
from pathlib import Path
import ast,base64,hashlib,json,runpy,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 initial=HERE/'pi-initial';work=HERE/'pi-native';assert not initial.exists();receipt=json.loads((work/'ssh-result.json').read_bytes());assert receipt['ssh_wait']==1 and b'misleading-indentation' in (work/'ssh.stderr').read_bytes()
 old_pins=json.loads((work/'source-pins.json').read_bytes());constants={}
 for node in ast.parse((work/'remote.py').read_bytes()).body:
  if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ('STEMS','BOUND','UNIT','ASYNC','ORIENTATION_TRANSFERS','RUN_NAME'):constants[node.targets[0].id]=ast.literal_eval(node.value)
 assert set(constants)=={'STEMS','BOUND','UNIT','ASYNC','ORIENTATION_TRANSFERS','RUN_NAME'}
 current={};raw_files={}
 for name,digest in old_pins.items():
  old=(work/'sources'/name).read_bytes();assert hashlib.sha256(old).hexdigest()==digest,name;p=ROOT/name;raw=p.read_bytes() if p.is_file() else old;raw_files[name]=raw;current[name]=hashlib.sha256(raw).hexdigest()
 changed=[n for n in old_pins if old_pins[n]!=current[n]];assert changed==['test_capture_win32.c'],changed
 work.rename(initial);work.mkdir(mode=0o700)
 for name,raw in raw_files.items():p=work/'sources'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
 (work/'source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
 header=dict(constants,INITIAL_PINS=old_pins,CURRENT_PINS=current,CORRECTED=base64.b64encode(raw_files['test_capture_win32.c']).decode())
 program=('\n'.join(k+'='+repr(v) for k,v in header.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,time
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
work=Path('/home/jamie/m1136-driver-builds')/RUN_NAME;info=work.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
for n,h in INITIAL_PINS.items():assert hashlib.sha256((work/n).read_bytes()).hexdigest()==h,n
prior_raw=(work/'commands.json').read_bytes();prior=json.loads(prior_raw);assert len(prior)==176 and prior[-1]['label']=='compile-bound-25' and prior[-1]['wait']==1 and prior[-1]['stderr']['bytes'] and all(not r['wait'] and not r['stderr']['bytes'] for r in prior[:-1])
with (work/'initial-commands.json').open('xb') as f:f.write(prior_raw)
(work/'test_capture_win32.c').rename(work/'test_capture_win32.initial.c');raw=base64.b64decode(CORRECTED,validate=True)
with (work/'test_capture_win32.c').open('xb') as f:f.write(raw)
(work/'test_capture_win32.c').chmod(0o400)
for n,h in CURRENT_PINS.items():assert hashlib.sha256((work/n).read_bytes()).hexdigest()==h,n
commands=prior[:-1];artifacts={};images={};orientation_images={};orientation_transfers={};reused={}
def run(label,argv):
 start=time.monotonic();r=subprocess.run(argv,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=180 if label.startswith('compile-bound-') else 90);row=dict(label=label,args=argv,wait=r.returncode,seconds=time.monotonic()-start,log_prefix='resume-'+label)
 for n in ('stdout','stderr'):
  raw=getattr(r,n);(work/('resume-'+label+'.'+n)).write_bytes(raw);row[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10));assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode());return r.stdout
def collect(path):
 raw=path.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[path.name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)];objects=[]
assert len(STEMS)==25
for i,stem in enumerate(STEMS):
 row=next(r for r in prior if r['label']=='compile-bound-'+str(i));path=work/('bound-'+str(i)+'.o');raw=path.read_bytes();assert row['args'][-1]==str(path) and str(native/(stem+'.c')) in row['args'] and raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<HH',raw,16)==(1,40);objects.append(str(path));reused[path.name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),source='driver_reimplementation/native/'+stem+'.c',source_sha256=CURRENT_PINS['driver_reimplementation/native/'+stem+'.c'])
obj=str(work/'bound-25-fixed.o');run('compile-bound-25',base+['-O2','-c','test_capture_win32.c','-o',obj]);objects.append(obj);binary=work/'bound-O2';run('link-bound',base+objects+['-o',str(binary)]);binary.chmod(0o500)
for case in BOUND:assert run('bound-'+case,[str(binary),case])==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
for pixel in ('rgb','gray','bw','indexed'):
 raw=run('preview-'+pixel,[str(binary),'ui-preview-'+pixel,'--dump-ui']);images[pixel]=base64.b64encode(raw).decode()
for pixel,name in enumerate(('bw','gray','rgb','indexed')):
 for flag in range(8):
  key='ui-'+str(pixel)+'-'+str(flag);raw=run(key,[str(binary),'ui-orientation-'+str(flag)+'-preview-'+name,'--dump-ui']);orientation_images[key]=base64.b64encode(raw).decode()
for case in ORIENTATION_TRANSFERS:orientation_transfers[case]=base64.b64encode(run('transfer-'+case,[str(binary),case,'--dump-orientation'])).decode()
for name in ('settings-O0','settings-O2','async-O0','async-O2','selection-O0','selection-O2','orientation-O0','orientation-O2','requests-O2','bound-O2'):collect(work/name)
for n,h in CURRENT_PINS.items():assert hashlib.sha256((work/n).read_bytes()).hexdigest()==h,n
assert len(commands)==1175 and len(artifacts)==10
print(json.dumps(dict(result='PASS-ARMv6-orientation-geometry-capture-and-UI-synthetic-resumed',directory=str(work),source_pins=CURRENT_PINS,commands=commands,initial_commands=prior,reused_objects=reused,corrected_test_source_only=True,artifacts=artifacts,images=images,orientation_images=orientation_images,orientation_transfers=orientation_transfers,settings_cases=len(UNIT),settings_builds=2,async_cases=len(ASYNC),async_builds=2,bound_cases=len(BOUND),ui_cases=121,orientation_cases=8000,orientation_builds=2,orientation_unit_groups=9,orientation_UI_images=32,orientation_transfer_images=192,selection_cases=2544,selection_builds=2,selection_unit_groups=8,request_groups=12,preview_images=4,uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,Windows_GDI_executed=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='Resume terminal synthetic-build GCC indentation-warning failure in the same task-owned uid1000 Pi directory. Preserve original source/failure, correct only test_capture_win32.c, reuse25 unchanged successful native objects and9 prior ELF tests, then run remaining770 cases and228 image outputs. No USB, services, documents or VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==current and len(result['commands'])==1175 and all(not r['wait'] and not r['stderr']['bytes'] for r in result['commands'])
 target=work/'binaries';target.mkdir(mode=0o700)
 for name,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=target/name;p.write_bytes(raw);p.chmod(0o400)
 for field,outdir,pins_key,reference in [('images','preview','image_pins','capture-host'),('orientation_images','orientation-UI','orientation_image_pins','orientation-images'),('orientation_transfers','orientation-transfers','orientation_transfer_pins','orientation-images')]:
  target=work/outdir;target.mkdir(mode=0o700);result[pins_key]={}
  for name,encoded in result.pop(field).items():
   raw=base64.b64decode(encoded,validate=True);ref=HERE/reference/(('ui-'+name if field=='images' else name)+'.stdout');assert raw==ref.read_bytes(),name;(target/(name+'.bin')).write_bytes(raw);result[pins_key][name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('commands','initial_commands','source_pins','artifacts','reused_objects','image_pins','orientation_image_pins','orientation_transfer_pins')}));return 0
if __name__=='__main__':raise SystemExit(main())
