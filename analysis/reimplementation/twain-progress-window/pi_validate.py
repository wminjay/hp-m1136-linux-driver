"""Ordinary uid1000 ARMv6 DSM/event and bound capture regression checks."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,runpy,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);src=runpy.run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES'];names=['driver_reimplementation/native/'+n for n in src]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_twain_events.c','test_twain_async.c','test_twain_progress.c','test_twain_cap_negotiation.c'];files={};pins={}
 for n in names:
  raw=(ROOT/n).read_bytes();p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[n]=base64.b64encode(raw).decode();pins[n]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');cases={str(bits):json.loads((HERE.parent/'twain-dsm-events'/('events-cases-'+str(bits)+'.json')).read_bytes()) for bits in (32,64)};bound=runpy.run_path(str(ROOT/'test_capture_win32.py'))['CASES'];async_cases=runpy.run_path(str(ROOT/'test_twain_async.py'))['CASES'];progress_cases=runpy.run_path(str(ROOT/'test_twain_progress.py'))['CASES'];progress_vectors=json.loads((HERE/'progress-cases.json').read_bytes());indicator_vectors=json.loads((HERE/'indicator-cases.json').read_bytes());name='twain-progress-window-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nEVENT_CASES='+repr(cases)+'\nBOUND='+repr(bound)+'\nASYNC_CASES='+repr(async_cases)+'\nPROGRESS_CASES='+repr(progress_cases)+'\nPROGRESS_VECTORS='+repr(progress_vectors)+'\nINDICATOR_VECTORS='+repr(indicator_vectors)+'\nRUN_NAME='+repr(name)+'\n').encode()+br'''
from pathlib import Path
import base64,ctypes as C,hashlib,json,os,stat,struct,subprocess,time
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={}
for n,encoded in FILES.items():
 p=work/n;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);raw=base64.b64decode(encoded,validate=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400);pins[n]=hashlib.sha256(raw).hexdigest()
def run(label,args):
 begin=time.monotonic();r=subprocess.run(args,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
 for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
 row=dict(label=label,args=args,wait=r.returncode,seconds=time.monotonic()-begin)
 for n in ('stdout','stderr'):
  raw=getattr(r,n);row[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10));assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode());return r.stdout
def collect(n):
 raw=(work/n).read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40;artifacts[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)];common=['twain_core','twain_scan_settings','twain_dib','twain_file','twain_events_win32']
async_common=['twain_core','twain_scan_settings','twain_dib','twain_file','twain_async_win32']
for opt in ('-O0','-O2'):
 name='async-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt,'-pthread',*[str(native/(n+'.c')) for n in async_common],'test_twain_async.c','-o',str(binary)]);binary.chmod(0o500)
 for case in ASYNC_CASES:assert run('execute-'+name+'-'+case,[str(binary),case])==(case+' async capture passed; real pthread, synthetic provider'+chr(10)).encode()
 collect(name)
progress_common=['twain_core','twain_scan_settings','twain_dib','twain_file','twain_progress_win32']
for opt in ('-O0','-O2'):
 name='progress-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt,'-pthread',*[str(native/(n+'.c')) for n in progress_common],'test_twain_progress.c','-o',str(binary)]);binary.chmod(0o500)
 for case in PROGRESS_CASES:assert run('execute-'+name+'-'+case,[str(binary),case])==(case+' native progress passed; synthetic Windows UI only'+chr(10)).encode()
 collect(name)
library=work/'libtwain_progress.so';run('compile-progress-shared',base+['-O2','-pthread','-shared','-fPIC',*[str(native/(n+'.c')) for n in progress_common],'test_twain_progress.c','-o',str(library)]);library.chmod(0o500);collect(library.name);progress_lib=C.CDLL(str(library));progress_lib.tp_progress_reference.argtypes=[C.c_uint32,C.c_uint32,C.c_void_p];progress_bytes=bytearray()
for case in PROGRESS_VECTORS:
 out=(C.c_ubyte*72)();assert not progress_lib.tp_progress_reference(case['phase'],case['packed'],out);body=bytes(out);assert len(progress_bytes)==case['offset'] and hashlib.sha256(body).hexdigest()==case['sha256'];progress_bytes.extend(body)
assert not progress_lib.tp_progress_reference_close();(work/'progress.output').write_bytes(progress_bytes)
library=work/'libtwain_indicators.so';run('compile-indicators-shared',base+['-O2','-shared','-fPIC',*[str(native/(n+'.c')) for n in common[:-1]],'test_twain_cap_negotiation.c','-o',str(library)]);library.chmod(0o500);collect(library.name);caplib=C.CDLL(str(library));caplib.cap_neg_step.argtypes=[C.c_uint16]*3+[C.c_void_p,C.c_void_p];caplib.cap_neg_step.restype=C.c_uint32;caplib.cap_neg_open();indicator_bytes=bytearray()
for case in INDICATOR_VECTORS:
 raw=bytes.fromhex(case['input']);inp=C.create_string_buffer(raw) if raw else None;out=(C.c_ubyte*64)();rc=caplib.cap_neg_step(0x100b,case['msg'],case['container'],inp,out);body=struct.pack('<I',rc)+bytes(out);assert len(indicator_bytes)==case['offset'] and hashlib.sha256(body).hexdigest()==case['sha256'];indicator_bytes.extend(body)
(work/'indicators.output').write_bytes(indicator_bytes)
library=work/'libtwain_events.so';run('compile-shared',base+['-O2','-shared','-fPIC','-DTE_BRIDGE_ONLY',*[str(native/(n+'.c')) for n in common],'test_twain_events.c','-o',str(library)]);library.chmod(0o500);collect(library.name);lib=C.CDLL(str(library));lib.te_reference.argtypes=[C.c_void_p,C.c_void_p];event_vectors={}
for bits,cases in EVENT_CASES.items():
 vectors=bytearray()
 for case in cases:
  inp=(C.c_uint32*16)(*case['input']);out=(C.c_ubyte*100)();assert not lib.te_reference(inp,out);body=bytes(out);assert hashlib.sha256(body).hexdigest()==case['sha256'] and len(vectors)==case['offset'];vectors.extend(body)
 (work/('events-'+bits+'.output')).write_bytes(vectors);event_vectors[bits]=base64.b64encode(vectors).decode()
stems=['scanner_acquire','scanner_capture_win32','scanner_usb_win32','twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp','twain_file_win32','twain_capture_win32','twain_resample','twain_color','scan_contrast','twain_palette_win32','scan_indexed_frame','scan_adaptive','scan_indexed','twain_events_win32','twain_async_win32','twain_progress_win32'];objects=[]
for i,source in enumerate([str(native/(n+'.c')) for n in stems]+['test_capture_win32.c']):
 obj=str(work/('bound-'+str(i)+'.o'));run('compile-bound-'+str(i),base+['-O2','-c',source,'-o',obj]);objects.append(obj)
binary=work/'bound-O2';run('link-bound',base+objects+['-o',str(binary)]);binary.chmod(0o500)
for case in BOUND:assert run('execute-bound-'+case,[str(binary),case])==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
collect(binary.name);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-modeless-progress-indicators-cancel-and-separate-window-worker-lifetimes',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,bound_cases=len(BOUND),unit_cases=len(ASYNC_CASES),unit_builds=2,progress_unit_cases=len(PROGRESS_CASES),progress_unit_builds=2,progress_vectors=base64.b64encode(progress_bytes).decode(),indicator_vectors=base64.b64encode(indicator_bytes).decode(),event_cases={bits:len(cases) for bits,cases in EVENT_CASES.items()},event_vectors=event_vectors,shared_library_loaded=True,uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,Windows_GDI_executed=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 progress O0/O2 35 cases/build, async32/build; original160 progress/117 indicators/700 DSM vector replay;454 bound synthetic API cases with current native-window and worker owners. No sudo, real USB/GDI, services, documents or Windows/VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==617
 for bits,encoded in result.pop('event_vectors').items():
  raw=base64.b64decode(encoded,validate=True);assert raw==(HERE.parent/'twain-dsm-events'/('original-events-'+bits+'.bin')).read_bytes();(work/('events-'+bits+'.output')).write_bytes(raw)
 for key,name,original in [('progress_vectors','progress.output','original-progress-vectors.bin'),('indicator_vectors','indicators.output','original-indicator-vectors.bin')]:
  raw=base64.b64decode(result.pop(key),validate=True);assert raw==(HERE/original).read_bytes();(work/name).write_bytes(raw)
 target=work/'binaries';target.mkdir(mode=0o700)
 for name,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=target/name;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')}));return 0
if __name__=='__main__':raise SystemExit(main())
