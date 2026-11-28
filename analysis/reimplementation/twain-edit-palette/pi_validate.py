"""Authorized ordinary-user ARMv6 producer/palette validation; synthetic only."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,runpy,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);src=runpy.run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES'];names=['driver_reimplementation/native/'+n for n in src]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_twain_palette.c'];files={};pins={}
 for n in names:
  raw=(ROOT/n).read_bytes();p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[n]=base64.b64encode(raw).decode();pins[n]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');cases=json.loads((HERE/'palette-codec-cases.json').read_bytes());expected=json.loads((HERE/'palette-codec-results.json').read_bytes());bound=runpy.run_path(str(ROOT/'test_capture_win32.py'))['CASES'];name='twain-edit-palette-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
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
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)];common=['twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp']
for opt in ('-O0','-O2'):
 name='palette-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt]+[str(native/(n+'.c')) for n in common]+['test_twain_palette.c','-o',str(binary)]);binary.chmod(0o500)
 assert run('execute-'+name,[str(binary)])==b'12 TWAIN palette ownership and transfer cases passed; synthetic only\n';collect(name)
stems=['scanner_acquire','scanner_capture_win32','scanner_usb_win32','twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp','twain_file_win32','twain_capture_win32','twain_resample','twain_color','scan_contrast'];objects=[]
for index,source in enumerate([str(native/(n+'.c')) for n in stems]+['test_capture_win32.c']):
 obj=str(work/('bound-'+str(index)+'.o'));run('compile-bound-'+str(index),base+['-O2','-c',source,'-o',obj]);objects.append(obj)
binary=work/'bound-O2';run('link-bound',base+objects+['-o',str(binary)]);binary.chmod(0o500)
for case in BOUND:assert run('execute-bound-'+case,[str(binary),case])==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
collect(binary.name)
library=work/'libtwain_palette.so';run('compile-shared',base+['-O2','-shared','-fPIC',str(native/'twain_dib.c'),str(native/'twain_bmp.c'),'-o',str(library)]);library.chmod(0o500);lib=C.CDLL(str(library))
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
lib.tw_dib_palette_size.argtypes=[C.c_void_p]*3;lib.tw_dib_palette_encode.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];callback=C.CFUNCTYPE(C.c_uint16,C.c_void_p,C.c_void_p,C.c_uint32);lib.tw_bmp_palette_encode.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32,C.c_void_p,callback]
vectors=bytearray()
for c in CASES:
 raw=bytes.fromhex(c['input']);inp=C.create_string_buffer(raw);page=Page(C.addressof(inp),0,len(raw),c['width'],c['height'],c['stride'],150,150,c['pixel']);palette=Palette.from_buffer_copy(bytes.fromhex(c['palette']));size=C.c_uint32();assert not lib.tw_dib_palette_size(C.byref(page),C.byref(palette),C.byref(size));out=(C.c_ubyte*size.value)();assert not lib.tw_dib_palette_encode(C.byref(page),C.byref(palette),out,len(out));dib=bytes(out);chunks=[]
 @callback
 def write(_,p,n):chunks.append(C.string_at(p,n));return 0
 scratch=(C.c_ubyte*((page.width*3+3)&~3))();assert not lib.tw_bmp_palette_encode(C.byref(page),C.byref(palette),scratch,len(scratch),None,write);bmp=b''.join(chunks)
 for n,data in [('dib',dib),('bmp',bmp)]:assert len(data)==c[n]['bytes'] and hashlib.sha256(data).hexdigest()==c[n]['sha256'];vectors.extend(data)
 assert inp.raw[:len(raw)]==raw
assert hashlib.sha256(vectors).hexdigest()==EXPECTED
(work/'palette-vectors.output').write_bytes(vectors);collect(library.name);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-owned-palettes-and-post-scale-producer',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,bound_cases=len(BOUND),contrast_cases=99,contrast_page_sessions=198,palette_cases=12,palette_builds=2,codec_cases=len(CASES),codec_images=2*len(CASES),shared_library_loaded=True,vector_sha256=EXPECTED,vectors=base64.b64encode(vectors).decode(),uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 palette owner O0/O2, current post-scale capture O2 with 240 synthetic API cases, and actual .so codec replay of 60 indexed DIB/BMP images including wide rows. No sudo, USB, services, user documents or Windows/VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==260
 raw=base64.b64decode(result.pop('vectors'),validate=True);assert raw==(HERE/'host-palette-vectors.bin').read_bytes();(work/'palette-vectors.output').write_bytes(raw);out=work/'binaries';out.mkdir(mode=0o700)
 for n,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=out/n;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')}));return 0
if __name__=='__main__':raise SystemExit(main())
