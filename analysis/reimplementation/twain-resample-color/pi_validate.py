"""Authorized ordinary-user Pi validation; synthetic color/resize data only."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange

def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);tree=ast.parse((ROOT/'tools/build_twain_resample_win32.py').read_bytes());stems=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SOURCES' for t in n.targets));names=['driver_reimplementation/native/'+n for n in stems]+['test_twain_color.c','test_twain_resample.c'];files={};pins={}
 for name in names:
  raw=(ROOT/name).read_bytes();p=work/'sources'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[name]=base64.b64encode(raw).decode();pins[name]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n')
 cases={n:json.loads((HERE/(n+'-cases.json')).read_text()) for n in ('conversion','dither','scan')};expected=json.loads((HERE/'original-reference-results.json').read_text())['vectors'];run_name='twain-resample-color-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nRUN_NAME='+repr(run_name)+'\nCASES='+repr(cases)+'\nEXPECTED='+repr(expected)+'\n').encode()+br'''
from pathlib import Path
import base64,ctypes as C,hashlib,json,os,stat,struct,subprocess,time
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={}
for name,encoded in FILES.items():
 p=work/name;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);raw=base64.b64decode(encoded,validate=True)
 with p.open('xb') as stream:stream.write(raw)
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
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-I'+str(native)];sources=[str(native/(n+'.c')) for n in ('twain_resample','twain_color')]
for fixture,opt in [('color','-O0'),('color','-O2'),('resample','-O2')]:
 name=fixture+'-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt]+sources+['test_twain_'+fixture+'.c','-o',str(binary)]);binary.chmod(0o500)
 wanted='12 scan color and enlargement groups passed; synthetic pixels only' if fixture=='color' else '10 cubic resample groups passed; synthetic pixels only'
 assert run('execute-'+name,[str(binary)])==(wanted+chr(10)).encode();collect(name)
library=work/'libtwain_resample_color.so';run('compile-shared',base+['-O2','-shared','-fPIC']+sources+['-o',str(library)]);library.chmod(0o500);lib=C.CDLL(str(library))
for n in ('tw_color_gray_to_bgr24','tw_color_bw_to_bgr24','tw_color_bgr_to_gray8','tw_color_swap24'):getattr(lib,n).argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
lib.tw_bw_dither_size.argtypes=[C.c_uint32,C.POINTER(C.c_uint32)];lib.tw_bw_dither_init.argtypes=[C.c_uint32,C.c_void_p,C.c_uint32];lib.tw_bw_dither_row.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
lib.tw_scan_enlarge.argtypes=[C.POINTER(Page),C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];lib.tw_scan_enlarge_workspace.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.POINTER(C.c_uint32)];lib.tw_scan_enlarge_output.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.POINTER(C.c_uint32),C.POINTER(C.c_uint32)]
vectors={n:bytearray() for n in ('conversion','dither','scan')}
for item in CASES['conversion']:
 width=item['width'];raw=bytes.fromhex(item['input']);expected=bytes.fromhex(item['output']);source=C.create_string_buffer(raw);out=(C.c_ubyte*(3*width))();fn=getattr(lib,{'gray':'tw_color_gray_to_bgr24','bw':'tw_color_bw_to_bgr24','to-gray':'tw_color_bgr_to_gray8','swap':'tw_color_swap24'}[item['mode']]);assert not fn(source,width,out,len(out)) and bytes(out[:len(expected)])==expected
 inplace=C.create_string_buffer(raw+bytes(3*width-len(raw)));assert not fn(inplace,width,inplace,C.sizeof(inplace)) and inplace.raw[:len(expected)]==expected;vectors['conversion'].extend(expected)
for item in CASES['dither']:
 width=item['width'];n=C.c_uint32();assert not lib.tw_bw_dither_size(width,C.byref(n));state=(C.c_ubyte*n.value)();assert not lib.tw_bw_dither_init(width,state,n.value)
 for row in item['rows']:
  raw=bytes.fromhex(row['input']);expected=bytes.fromhex(row['output']);source=C.create_string_buffer(raw);out=(C.c_ubyte*((width+7)//8))();assert not lib.tw_bw_dither_row(source,width,out,len(out),state,n.value) and bytes(out)==expected;vectors['dither'].extend(bytes(out))
for item in CASES['scan']:
 sw,sh,dw,dh,pixel=(item[n] for n in ('sw','sh','dw','dh','pixel'));raw=bytes.fromhex(item['input']);bits=(1,8,24)[pixel];logical=(sw*bits+7)//8;stride=(((sw+7)//8+3)&~3) if pixel==0 else sw*(1 if pixel==1 else 3)+2
 raw=b''.join(raw[y*logical:(y+1)*logical]+bytes([0xe7])*(stride-logical) for y in range(sh));source=C.create_string_buffer(raw);page=Page(C.addressof(source),0,len(raw),sw,sh,stride,150,150,pixel);size=C.c_uint32();out_stride=C.c_uint32();needed=C.c_uint32();assert not lib.tw_scan_enlarge_output(dw,dh,pixel,C.byref(out_stride),C.byref(size));assert not lib.tw_scan_enlarge_workspace(sw,dw,pixel,C.byref(needed));out=(C.c_ubyte*size.value)();scratch=(C.c_float*((needed.value+3)//4))()
 assert not lib.tw_scan_enlarge(C.byref(page),dw,dh,out,len(out),scratch,C.sizeof(scratch));logical=(dw*bits+7)//8;pixels=b''.join(bytes(out[y*out_stride.value:y*out_stride.value+logical]) for y in range(dh));assert len(pixels)==item['output_bytes'] and hashlib.sha256(pixels).hexdigest()==item['output_sha256'] and source.raw[:len(raw)]==raw;vectors['scan'].extend(pixels)
 if pixel==0:
  for y in range(dh):assert not any(out[y*out_stride.value+logical:(y+1)*out_stride.value])
for name,raw in vectors.items():
 assert len(raw)==EXPECTED[name]['bytes'] and hashlib.sha256(raw).hexdigest()==EXPECTED[name]['sha256'];p=work/(name+'-vectors.output');p.write_bytes(raw);p.chmod(0o400)
collect(library.name);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-current-ARMv6-three-format-scan-enlargement',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,shared_library_loaded=True,conversion_cases=144,conversion_inplace_cases=144,dither_rows=275,scan_frames=180,vectors={n:dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode()) for n,raw in vectors.items()},uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 color/dither/three-format enlargement O0/O2, prior raw-kernel regression and .so load for 288 conversions, 275 stateful rows and 180 scan fixtures; synthetic only; no sudo, USB, services, documents, Windows or VM actions')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==7
 for name,item in result['vectors'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert raw==(HERE/('original-'+name+'-vectors.bin')).read_bytes();(work/(name+'-vectors.output')).write_bytes(raw)
 binaries=work/'binaries';binaries.mkdir(mode=0o700)
 for name,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=binaries/name;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(result=result['result'],commands=7,binaries=4,retrieved_vectors_match=True)));return 0
if __name__=='__main__':raise SystemExit(main())
