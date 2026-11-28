"""Authorized ordinary-user ARMv6 constructor validation, synthetic inputs only."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);names=['driver_reimplementation/native/'+n for n in ('twain_core.h','scan_adaptive.h','scan_adaptive.c')]+['test_scan_adaptive.c'];files={};pins={}
 for n in names:
  raw=(ROOT/n).read_bytes();p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[n]=base64.b64encode(raw).decode();pins[n]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');ref=json.loads((HERE/'original-reference-results.json').read_bytes());cases=json.loads((HERE/'cases.json').read_bytes());profiles=json.loads((HERE/'profiles.json').read_bytes());name='adaptive-palette-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nCASES='+repr(cases)+'\nPROFILES='+repr(profiles)+'\nEXPECTED='+repr(ref['sha256'])+'\nRUN_NAME='+repr(name)+'\n').encode()+br'''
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
 start=time.monotonic();r=subprocess.run(args,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
 row=dict(label=label,args=args,wait=r.returncode,seconds=time.monotonic()-start)
 for n in ('stdout','stderr'):
  raw=getattr(r,n);(work/(label+'.'+n)).write_bytes(raw);row[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10));assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode());return r.stdout
def collect(n):
 raw=(work/n).read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40;artifacts[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-I'+str(native)]
for opt in ('-O0','-O2'):
 name='adaptive-'+opt[1:];run('compile-'+name,base+[opt,str(native/'scan_adaptive.c'),'test_scan_adaptive.c','-o',str(work/name)]);(work/name).chmod(0o500);assert run('execute-'+name,[str(work/name)])==b'18 adaptive palette, reservation and ownership groups passed; synthetic only\n';collect(name)
library=work/'libscan_adaptive.so';run('compile-shared',base+['-O2','-shared','-fPIC',str(native/'scan_adaptive.c'),'-o',str(library)]);library.chmod(0o500);collect(library.name);lib=C.CDLL(str(library))
class System(C.Structure):_fields_=[('reserved',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class Result(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256),('match',C.c_uint32),('dither',C.c_uint32),('table',C.c_uint32*32768)]
assert C.sizeof(Result)==132108
lib.qa_palette_workspace.argtypes=[C.c_void_p];lib.qa_palette_workspace.restype=C.c_uint16;lib.qa_palette_build.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint16,C.c_uint16,C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];lib.qa_palette_build.restype=C.c_uint16
size=C.c_uint32();assert not lib.qa_palette_workspace(C.byref(size)) and size.value==2099204;workspace=(C.c_uint32*((size.value+3)//4))();got=Result();system=System()
for i in range(256):
 rgb=[(i*(17+c*26)+c*39+13)&255 for c in range(3)];system.colors[i][:]=[rgb[2],rgb[1],rgb[0],0]
system_before=bytes(system)[4:];profiles={c['name']:c for c in PROFILES};vectors=bytearray()
for c in CASES:
 p=profiles[c['profile']];data=bytes.fromhex(p['input']);source=C.create_string_buffer(data);system.reserved=c['reserved'];assert not lib.qa_palette_build(source,len(data),p['width'],p['height'],p['stride'],c['maximum'],c['fast'],C.byref(system),C.byref(got),workspace,size.value);raw=bytes(got);assert hashlib.sha256(raw).hexdigest()==c['sha256'] and source.raw[:len(data)]==data and bytes(system)[4:]==system_before;vectors.extend(raw)
assert hashlib.sha256(vectors).hexdigest()==EXPECTED
(work/'adaptive-vectors.output').write_bytes(vectors);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-adaptive-palette-construction',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,unit_groups=18,unit_builds=2,cases=len(CASES),profiles=len(PROFILES),shared_library_loaded=True,workspace_bytes=size.value,vector_sha256=EXPECTED,vectors=base64.b64encode(vectors).decode(),uid=1000,root_invocations=0,USB_opened=False,GDI_accessed=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 adaptive palette O0/O2 ownership and boundary tests; .so replay of112 original palette/map outputs. Synthetic inputs only, no sudo, USB, GDI, services, user documents or Windows/VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==5;raw=base64.b64decode(result.pop('vectors'),validate=True);assert raw==(HERE/'original-adaptive-vectors.bin').read_bytes();(work/'adaptive-vectors.output').write_bytes(raw);target=work/'binaries';target.mkdir(mode=0o700)
 for n,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=target/n;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('commands','source_pins','artifacts')}));return 0
if __name__=='__main__':raise SystemExit(main())
