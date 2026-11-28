"""Authorized ordinary-user ARMv6 full-frame replay, synthetic input only."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);native=('twain_core.h','scan_indexed_frame.h','scan_indexed_frame.c','scan_adaptive.h','scan_adaptive.c','scan_indexed.h','scan_indexed.c','twain_resample.h','twain_resample.c','twain_color.h','twain_color.c');names=['driver_reimplementation/native/'+n for n in native]+['test_scan_indexed_frame.c'];files={};pins={}
 for n in names:
  raw=(ROOT/n).read_bytes();p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[n]=base64.b64encode(raw).decode();pins[n]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');ref=json.loads((HERE/'original-reference-results.json').read_bytes());cases=json.loads((HERE/'cases.json').read_bytes());palettes=json.loads((HERE/'palettes.json').read_bytes());name='indexed-frame-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nCASES='+repr(cases)+'\nPALETTES='+repr(palettes)+'\nEXPECTED='+repr(ref['sha256'])+'\nRUN_NAME='+repr(name)+'\n').encode()+br'''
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
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-I'+str(native)];sources=[str(native/n) for n in ('scan_indexed_frame.c','scan_adaptive.c','scan_indexed.c','twain_resample.c','twain_color.c')]
for opt in ('-O0','-O2'):
 name='frame-'+opt[1:];run('compile-'+name,base+[opt,*sources,'test_scan_indexed_frame.c','-o',str(work/name)]);(work/name).chmod(0o500);assert run('execute-'+name,[str(work/name)])==b'14 indexed frame conversion, palette enlargement and ownership groups passed; synthetic only\n';collect(name)
library=work/'libscan_indexed_frame.so';run('compile-shared',base+['-O2','-shared','-fPIC',*sources,'-o',str(library)]);library.chmod(0o500);collect(library.name);lib=C.CDLL(str(library))
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class System(C.Structure):_fields_=[('reserved',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
lib.si_convert_workspace.argtypes=[C.c_uint32,C.c_void_p];lib.si_convert.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.c_void_p,C.c_void_p,C.c_uint32,C.c_void_p,C.c_void_p,C.c_uint32];lib.si_enlarge_workspace.argtypes=[C.c_uint32,C.c_uint32,C.c_void_p];lib.si_enlarge.argtypes=[C.c_void_p,C.c_void_p,C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
for name in ('si_convert_workspace','si_convert','si_enlarge_workspace','si_enlarge'):getattr(lib,name).restype=C.c_uint16
system=System()
for i in range(256):system.colors[i][:]=[(i*69+91)&255,(i*43+52)&255,(i*17+13)&255,0]
palettes={p['name']:struct.pack('<I',p['count'])+bytes.fromhex(p['colors'])+bytes(1024-4*p['count']) for p in PALETTES};vectors=bytearray();in_place=0
for c in CASES:
 data=bytes.fromhex(c['input']);source=C.create_string_buffer(data);workspace=(C.c_uint32*((c['workspace_bytes']+3)//4))();size=C.c_uint32();out=(C.c_ubyte*c['output_bytes'])();palette=Palette()
 if c['kind']=='convert':
  system.reserved=c['reserved'];before=bytes(system);assert not lib.si_convert_workspace(c['width'],C.byref(size)) and size.value==c['workspace_bytes'];assert not lib.si_convert(source,len(data),c['width'],c['height'],c['stride'],c['selector'],C.byref(system),out,len(out),C.byref(palette),workspace,C.sizeof(workspace));assert bytes(system)==before
 else:
  raw=palettes[c['palette']];C.memmove(C.byref(palette),raw,len(raw));before=bytes(palette);page=Page(C.addressof(source),None,len(data),c['sw'],c['sh'],c['stride'],150,150,3);assert not lib.si_enlarge_workspace(c['sw'],c['dw'],C.byref(size)) and size.value==c['workspace_bytes'];assert not lib.si_enlarge(C.byref(page),C.byref(palette),c['dw'],c['dh'],out,len(out),workspace,C.sizeof(workspace));assert bytes(palette)==before
 errors=bytes(workspace)[c['error_offset_in_work']:c['error_offset_in_work']+c['error_bytes']] if c['error_bytes'] else b'';raw=bytes(palette)+bytes(out)+errors;assert hashlib.sha256(raw).hexdigest()==c['sha256'] and source.raw[:len(data)]==data;vectors.extend(raw)
 if c['kind']=='convert':
  original_palette=bytes(palette);assert not lib.si_convert(source,len(data),c['width'],c['height'],c['stride'],c['selector'],C.byref(system),source,len(out),C.byref(palette),workspace,C.sizeof(workspace));assert source.raw[:len(out)]==bytes(out) and source.raw[len(out):len(data)]==data[len(out):] and bytes(palette)==original_palette;in_place+=1
assert hashlib.sha256(vectors).hexdigest()==EXPECTED
(work/'frame-vectors.output').write_bytes(vectors);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-indexed-frame-conversion-and-enlargement',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,unit_groups=14,unit_builds=2,cases=len(CASES),conversion_frames=48,enlargement_frames=192,in_place_frames=in_place,shared_library_loaded=True,vector_sha256=EXPECTED,vectors=base64.b64encode(vectors).decode(),uid=1000,root_invocations=0,USB_opened=False,GDI_accessed=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 indexed frame conversion/enlargement O0/O2 and .so replay of240 acquired outputs/error arrays,48 in-place conversions. Synthetic only; no sudo, USB, GDI, services, documents or Windows/VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==5;raw=base64.b64decode(result.pop('vectors'),validate=True);assert raw==(HERE/'original-frame-vectors.bin').read_bytes();(work/'frame-vectors.output').write_bytes(raw);target=work/'binaries';target.mkdir(mode=0o700)
 for n,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=target/n;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('commands','source_pins','artifacts')}));return 0
if __name__=='__main__':raise SystemExit(main())
