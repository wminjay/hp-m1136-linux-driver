"""Authorized ordinary-user ARMv6 palette query replay and capture regression."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,runpy,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange

def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);src=runpy.run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES'];names=['driver_reimplementation/native/'+n for n in src]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_twain_palette_init.c'];files={};pins={}
 for n in names:
  raw=(ROOT/n).read_bytes();p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[n]=base64.b64encode(raw).decode();pins[n]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');cases=json.loads((HERE/'original-initializer-cases.json').read_bytes());expected=json.loads((HERE/'original-initializer-results.json').read_bytes());bound=runpy.run_path(str(ROOT/'test_capture_win32.py'))['CASES'];name='twain-palette-init-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nCASES='+repr(cases)+'\nBOUND='+repr(bound)+'\nEXPECTED='+repr(expected['sha256'])+'\nRUN_NAME='+repr(name)+'\n').encode()+br'''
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
 raw=(work/n).read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40
 artifacts[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)];common=['twain_core','twain_scan_settings','twain_dib','twain_file','twain_palette_win32']
for opt in ('-O0','-O2'):
 name='palette-init-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt]+[str(native/(n+'.c')) for n in common]+['test_twain_palette_init.c','-o',str(binary)]);binary.chmod(0o500)
 assert run('execute-'+name,[str(binary)])==b'15 TWAIN palette initialization and GDI ownership cases passed; synthetic only\n';collect(name)
library=work/'libtwain_palette_init.so';run('compile-shared',base+['-O2','-shared','-fPIC']+[str(native/(n+'.c')) for n in common]+['test_twain_palette_init.c','-o',str(library)]);library.chmod(0o500);lib=C.CDLL(str(library));lib.palette_init_reference.argtypes=[C.c_uint32]*4+[C.c_void_p];lib.palette_init_reference.restype=C.c_uint16;out=(C.c_ubyte*4112)();vectors=bytearray()
for case in CASES:
 assert not lib.palette_init_reference(case['reserved'],int(case['dc']),int(case['palette_device']),case['seed'],out);vectors.extend(bytes(out))
assert hashlib.sha256(vectors).hexdigest()==EXPECTED;collect(library.name);(work/'palette-init-vectors.output').write_bytes(vectors)
stems=['scanner_acquire','scanner_capture_win32','scanner_usb_win32','twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp','twain_file_win32','twain_capture_win32','twain_resample','twain_color','scan_contrast','twain_palette_win32'];objects=[]
for index,source in enumerate([str(native/(n+'.c')) for n in stems]+['test_capture_win32.c']):
 obj=str(work/('bound-'+str(index)+'.o'));run('compile-bound-'+str(index),base+['-O2','-c',source,'-o',obj]);objects.append(obj)
binary=work/'bound-O2';run('link-bound',base+objects+['-o',str(binary)]);binary.chmod(0o500)
for case in BOUND:assert run('execute-bound-'+case,[str(binary),case])==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
collect(binary.name);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-palette-init-cache-query-and-current-bound-capture-regression',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,bound_cases=len(BOUND),initializer_cases=15,initializer_builds=2,reference_cases=len(CASES),shared_library_loaded=True,vector_sha256=EXPECTED,vectors=base64.b64encode(vectors).decode(),uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,Windows_GDI_executed=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 palette initializer/GDI ownership O0/O2 tests and actual .so replay of 259 acquired initializer vectors; current bound capture O2 with 240 synthetic API cases. No sudo, USB, services, user documents or Windows/VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==261
 raw=base64.b64decode(result.pop('vectors'),validate=True);assert raw==(HERE/'original-initializer-vectors.bin').read_bytes();(work/'palette-init-vectors.output').write_bytes(raw);out=work/'binaries';out.mkdir(mode=0o700)
 for n,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=out/n;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')}));return 0
if __name__=='__main__':raise SystemExit(main())
