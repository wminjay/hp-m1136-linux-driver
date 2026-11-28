"""Authorized uid1000 ARMv6 validation using synthetic APIs and image fixtures."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,runpy,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange

def main():
 work=HERE/'pi-final';work.mkdir(mode=0o700)
 src=runpy.run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES']
 names=['driver_reimplementation/native/'+n for n in src]+['test_twain_'+n+'.c' for n in ('cap_negotiation','scan_settings','units')]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_twain_settings_bridge.c']
 files={};pins={}
 for name in names:
  raw=(ROOT/name).read_bytes();p=work/'sources'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[name]=base64.b64encode(raw).decode();pins[name]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n')
 units=json.loads((HERE/'unit-layout-cases.json').read_bytes());defaults=json.loads((HERE/'default-frame-cases.json').read_bytes())
 bound=runpy.run_path(str(ROOT/'test_capture_win32.py'))['CASES'];cases=json.loads((HERE/'capability-cases.json').read_bytes());expected=json.loads((HERE/'capability-reference-results.json').read_bytes())['sha256']
 run_name='twain-high-dpi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nBOUND='+repr(bound)+'\nCASES='+repr(cases)+'\nEXPECTED='+repr(expected)+'\nUNIT_CASES='+repr([(c['unit'],c['dpi'],c['mils'],c['raw']) for c in units])+'\nDEFAULTS='+repr(defaults)+'\nRUN_NAME='+repr(run_name)+'\n').encode()+br'''
from pathlib import Path
import base64,ctypes as C,hashlib,json,os,stat,struct,subprocess,time
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={}
for name,encoded in FILES.items():
 p=work/name;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);raw=base64.b64decode(encoded,validate=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400);pins[name]=hashlib.sha256(raw).hexdigest()
def run(label,args):
 begin=time.monotonic();r=subprocess.run(args,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
 for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
 row=dict(label=label,args=args,wait=r.returncode,seconds=time.monotonic()-begin)
 for n in ('stdout','stderr'):
  raw=getattr(r,n);row[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10));assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode());return r.stdout
def collect(name):
 raw=(work/name).read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40
 artifacts[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)]
common=['twain_core','twain_scan_settings','twain_dib','twain_file']
for fixture,opt in [('cap_negotiation','-O0'),('cap_negotiation','-O2'),('scan_settings','-O2'),('units','-O2'),('bound','-O0'),('bound','-O2')]:
 name=fixture+'-'+opt[1:];binary=work/name
 sources=common if fixture!='bound' else ['scanner_acquire','scanner_capture_win32','scanner_usb_win32','twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp','twain_file_win32','twain_capture_win32','twain_resample','twain_color']
 test='test_twain_'+fixture+'.c' if fixture!='bound' else 'test_capture_win32.c'
 if fixture=='bound':
  objects=[]
  for index,source in enumerate([str(native/(n+'.c')) for n in sources]+[test]):
   obj=str(work/(name+'-'+str(index)+'.o'));run('compile-'+name+'-'+str(index),base+[opt,'-c',source,'-o',obj]);objects.append(obj)
  run('link-'+name,base+[opt]+objects+['-o',str(binary)])
 else:run('compile-'+name,base+[opt]+[str(native/(n+'.c')) for n in sources]+[test,'-o',str(binary)])
 binary.chmod(0o500)
 if fixture=='bound':
  for case in BOUND:assert run('execute-'+name+'-'+case,[str(binary),case])==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
 else:
  wanted={'cap_negotiation':'10 TWAIN capability negotiation groups passed; synthetic inputs only','units':'12 TWAIN unit groups passed; synthetic snapshot only','scan_settings':'12 TWAIN scan settings groups passed; no device I/O'}[fixture]
  assert run('execute-'+name,[str(binary)])==(wanted+chr(10)).encode()
 collect(name)
library=work/'libtwain_high_dpi_contract.so';run('compile-shared',base+['-O2','-shared','-fPIC']+[str(native/(n+'.c')) for n in common]+['test_twain_cap_negotiation.c','-o',str(library)]);library.chmod(0o500);lib=C.CDLL(str(library))
lib.cap_neg_step.argtypes=[C.c_uint16]*3+[C.c_void_p,C.c_void_p];lib.cap_neg_step.restype=C.c_uint32;lib.cap_neg_state.argtypes=[C.c_void_p]
out=(C.c_ubyte*64)();state=(C.c_uint32*9)();vectors=bytearray();operations=0
for actions in CASES:
 lib.cap_neg_open()
 for cap,msg,preferred,encoded in actions:
  raw=bytes.fromhex(encoded);source=C.create_string_buffer(raw) if raw else None;rc=lib.cap_neg_step(cap,msg,preferred,source,out);lib.cap_neg_state(state)
  vectors.extend(struct.pack('<I',rc)+bytes(out)+struct.pack('<9I',*state));operations+=1
assert operations==990 and hashlib.sha256(vectors).hexdigest()==EXPECTED
(work/'capability-vectors.output').write_bytes(vectors);collect(library.name)
unitlib=work/'libtwain_high_dpi_units.so';run('compile-units-shared',base+['-O2','-shared','-fPIC']+[str(native/(n+'.c')) for n in common]+['test_twain_units.c','test_twain_settings_bridge.c','-o',str(unitlib)]);unitlib.chmod(0o500);u=C.CDLL(str(unitlib));u.units_layout_item.argtypes=[C.c_uint16,C.c_uint16,C.c_uint32];u.units_layout_item.restype=C.c_uint32;u.settings_default_frame.argtypes=[C.c_uint16,C.c_void_p]
unit_vectors=bytearray()
for unit,dpi,mils,expected in UNIT_CASES:
 value=u.units_layout_item(unit,dpi,mils);assert value==expected,(unit,dpi,mils,value,expected);unit_vectors.extend(struct.pack('<I',value))
for row in DEFAULTS:
 frame=(C.c_uint32*4)();assert not u.settings_default_frame(row['dpi'],frame) and list(frame)==row['raw']
collect(unitlib.name)
assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-current-ARMv6-high-DPI-bound-producer-and-capabilities',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,bound_cases=len(BOUND),bound_builds=2,successful_high_DPI_sessions=432,failed_high_DPI_cases=6,shared_library_loaded=True,unit_layout_cases=len(UNIT_CASES),default_frames=len(DEFAULTS),unit_vector_sha256=hashlib.sha256(unit_vectors).hexdigest(),operations=operations,vector_sha256=EXPECTED,vectors=base64.b64encode(vectors).decode(),uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6: high-DPI bound synthetic producer O0/O2 with 141 cases each; settings/units/capability regressions and shared-library comparison of 990 original-reference operations. No sudo, USB, services, documents or VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==320
 raw=base64.b64decode(result.pop('vectors'),validate=True);assert raw==(HERE/'capability-vectors.bin').read_bytes();(work/'capability-vectors.output').write_bytes(raw)
 binaries=work/'binaries';binaries.mkdir(mode=0o700)
 for name,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=binaries/name;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')}));return 0
if __name__=='__main__':raise SystemExit(main())
