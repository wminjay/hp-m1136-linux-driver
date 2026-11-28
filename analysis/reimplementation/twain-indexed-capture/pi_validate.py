"""Ordinary-user ARMv6 synthetic full indexed capture and metadata replay."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,runpy,secrets,sys
from capture_wire import verify
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);src=runpy.run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES'];names=['driver_reimplementation/native/'+n for n in src]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_twain_indexed.c','test_twain_cap_negotiation.c'];files={};pins={}
 for n in names:
  raw=(ROOT/n).read_bytes();p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[n]=base64.b64encode(raw).decode();pins[n]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');caps=json.loads((HERE/'cap-cases.json').read_bytes());dibs=json.loads((HERE/'dib-cases.json').read_bytes());bound=runpy.run_path(str(ROOT/'test_capture_win32.py'))['CASES'];name='twain-indexed-capture-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nCAPS='+repr(caps)+'\nDIBS='+repr(dibs)+'\nBOUND='+repr(bound)+'\nRUN_NAME='+repr(name)+'\n').encode()+br'''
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
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)];common=['twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp']
for opt in ('-O0','-O2'):
 name='indexed-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt,*[str(native/(n+'.c')) for n in common],'test_twain_indexed.c','-o',str(binary)]);binary.chmod(0o500);assert run('execute-'+name,[str(binary)])==b'8 indexed TWAIN ownership, cache and transfer groups passed; synthetic only\n';collect(name)
library=work/'libtwain_indexed.so';run('compile-shared',base+['-O2','-shared','-fPIC',*[str(native/(n+'.c')) for n in common],'test_twain_cap_negotiation.c','-o',str(library)]);library.chmod(0o500);collect(library.name);lib=C.CDLL(str(library));lib.cap_neg_step.argtypes=[C.c_uint16,C.c_uint16,C.c_uint16,C.c_void_p,C.c_void_p];lib.cap_neg_step.restype=C.c_uint32;lib.cap_neg_state.argtypes=[C.c_void_p];lib.cap_neg_open();cap_vectors=bytearray()
for c in CAPS:
 data=bytes.fromhex(c['input']);inp=C.create_string_buffer(data) if data else None;out=(C.c_ubyte*64)();state=(C.c_uint32*9)();rc=lib.cap_neg_step(c['cap'],c['msg'],c['preferred'],inp,out);lib.cap_neg_state(state);body=struct.pack('<I',rc)+bytes(out)+bytes(state);assert hashlib.sha256(body).hexdigest()==c['sha256'];cap_vectors.extend(body)
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
lib.tw_dib_palette_size.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p];lib.tw_dib_palette_encode.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];dib_vectors=bytearray()
for c in DIBS:
 w,h=c['width'],c['height'];indices=bytes.fromhex(c['indices']);data=b''.join(indices[y*w:(y+1)*w]+b'\xe7\xe7' for y in range(h));source=C.create_string_buffer(data);p=Page(C.addressof(source),None,len(data),w,h,w+2,c['dpi'],c['dpi'],3);pal=Palette();pal.count=c['count'];raw=bytes.fromhex(c['palette']);C.memmove(C.addressof(pal)+4,raw,len(raw));n=C.c_uint32();assert not lib.tw_dib_palette_size(C.byref(p),C.byref(pal),C.byref(n));out=(C.c_ubyte*n.value)();assert not lib.tw_dib_palette_encode(C.byref(p),C.byref(pal),out,n.value);body=bytes(out);assert hashlib.sha256(body).hexdigest()==c['sha256'] and source.raw[:len(data)]==data;dib_vectors.extend(body)
(work/'cap-vectors.output').write_bytes(cap_vectors);(work/'dib-vectors.output').write_bytes(dib_vectors)
stems=['scanner_acquire','scanner_capture_win32','scanner_usb_win32','twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp','twain_file_win32','twain_capture_win32','twain_resample','twain_color','scan_contrast','twain_palette_win32','scan_indexed_frame','scan_adaptive','scan_indexed'];objects=[]
for i,source in enumerate([str(native/(n+'.c')) for n in stems]+['test_capture_win32.c']):
 obj=str(work/('bound-'+str(i)+'.o'));run('compile-bound-'+str(i),base+['-O2','-c',source,'-o',obj]);objects.append(obj)
binary=work/'bound-O2';run('link-bound',base+objects+['-o',str(binary)]);binary.chmod(0o500);captures={}
for case in BOUND:
 pieces=case.split('-');dump=len(pieces)==3 and pieces[0]=='indexed' and pieces[1].isdigit() and pieces[2].isdigit();body=run('execute-bound-'+case,[str(binary),case,*(['--dump-indexed'] if dump else [])])
 if dump:captures[case]=dict(bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),data=base64.b64encode(body).decode())
 else:assert body==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
collect(binary.name);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-indexed-bound-capture-caches-three-transfers-and-metadata',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,bound_cases=len(BOUND),indexed_configs=51,indexed_transfer_commands=len(captures),indexed_frames=2*len(captures),unit_groups=8,unit_builds=2,cap_cases=len(CAPS),dib_cases=len(DIBS),shared_library_loaded=True,cap_vectors=base64.b64encode(cap_vectors).decode(),dib_vectors=base64.b64encode(dib_vectors).decode(),captures=captures,uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,Windows_GDI_executed=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 indexed ownership/cache/three-transfer O0/O2 tests; .so replay147 original capability and64 original DIB cases; actual bound C pipeline396 synthetic API cases including153 full transfer dumps and fresh system colors. No sudo, USB/GDI OS, services, documents or Windows/VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==420
 for field,name,reference in [('cap_vectors','cap-vectors.output','original-cap-vectors.bin'),('dib_vectors','dib-vectors.output','original-dib-vectors.bin')]:
  raw=base64.b64decode(result.pop(field),validate=True);assert raw==(HERE/reference).read_bytes();(work/name).write_bytes(raw)
 captures=work/'captures';captures.mkdir(mode=0o700);cases=json.loads((HERE/'capture-cases.json').read_bytes());reference=(HERE/'original-capture-vectors.bin').read_bytes();decoded=0
 for name,item in result['captures'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];i,xfer=map(int,name.split('-')[1:]);checked=verify(raw,cases[i],xfer,reference);decoded+=checked['independent_images_decoded'];item.update(checked);(captures/(name+'.bin')).write_bytes(raw);assert raw==(HERE/'capture-host'/(name+'.stdout')).read_bytes()
 result['independent_images_decoded_after_retrieval']=decoded;target=work/'binaries';target.mkdir(mode=0o700)
 for name,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=target/name;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts','captures')}));return 0
if __name__=='__main__':raise SystemExit(main())
