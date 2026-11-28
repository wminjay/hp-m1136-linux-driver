"""Run only new cubic synthetic fixtures on ordinary uid authorized Pi."""
from pathlib import Path
import ast,base64,ctypes as C,datetime,hashlib,json,random,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange

def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);names=['driver_reimplementation/native/'+n for n in ('twain_core.h','twain_resample.h','twain_resample.c')]+['test_twain_resample.c'];files={};pins={}
 for name in names:
  raw=(ROOT/name).read_bytes();p=work/'sources'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[name]=base64.b64encode(raw).decode();pins[name]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n')
 # Recreate the explicit inputs for the acquired row-vector record, and
 # validate their order against the complete existing host reference bytes.
 lib=C.CDLL(str(HERE/'resample-reference.dylib'));lib.tw_cubic_row8.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint16,C.c_void_p,C.c_void_p,C.c_void_p]
 rng=random.Random(0x1136c0b);rows=[];vector=bytearray()
 for width in range(1,34):
  for channels in (1,3):
   for new in sorted({width,width+1,width*2,width*3,width*4,width*16}):
    raw=bytes(rng.randrange(256) for _ in range(width*channels));buffer=C.create_string_buffer(raw);out=(C.c_ubyte*(new*channels))();coeff=(C.c_float*(width*channels))();aux=(C.c_float*(width*channels))()
    assert not lib.tw_cubic_row8(buffer,width,new,channels,out,coeff,aux);vector.extend(bytes(out)+bytes(coeff));rows.append([width,new,channels,raw.hex()])
 assert vector==(HERE/'original-row-vectors.bin').read_bytes();(HERE/'row-cases.json').write_text(json.dumps(rows,indent=2)+'\n')
 images=json.loads((HERE/'RGB-cases.json').read_text());expected=json.loads((HERE/'original-reference-results.json').read_text());run_name='twain-resample-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nRUN_NAME='+repr(run_name)+'\nROWS='+repr(rows)+'\nIMAGES='+repr(images)+'\nROW_SHA='+repr(expected['row_vector_sha256'])+'\nIMAGE_SHA='+repr(expected['RGB_vector_sha256'])+'\n').encode()+br'''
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
 p=work/name;raw=p.read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40
 artifacts[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-I'+str(native)]
for opt in ('-O0','-O2'):
 name='resample-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt,str(native/'twain_resample.c'),'test_twain_resample.c','-o',str(binary)]);binary.chmod(0o500)
 assert run('execute-'+name,[str(binary)])==b'10 cubic resample groups passed; synthetic pixels only'+bytes([10]);collect(name)
library=work/'libtwain_resample.so';run('compile-shared',base+['-O2','-shared','-fPIC',str(native/'twain_resample.c'),'-o',str(library)]);library.chmod(0o500)
lib=C.CDLL(str(library));lib.tw_cubic_row8.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint16,C.c_void_p,C.c_void_p,C.c_void_p]
row_vectors=bytearray()
for width,new,channels,encoded in ROWS:
 raw=bytes.fromhex(encoded);buffer=C.create_string_buffer(raw);out=(C.c_ubyte*(new*channels))();coeff=(C.c_float*(width*channels))();aux=(C.c_float*(width*channels))()
 assert not lib.tw_cubic_row8(buffer,width,new,channels,out,coeff,aux);row_vectors.extend(bytes(out)+bytes(coeff))
assert len(ROWS)==394 and hashlib.sha256(row_vectors).hexdigest()==ROW_SHA
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
lib.tw_cubic_enlarge8.argtypes=[C.POINTER(Page),C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];lib.tw_cubic_workspace.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.POINTER(C.c_uint32)]
image_vectors=bytearray()
for item in IMAGES:
 sw,sh,dw,dh=(item[n] for n in ('sw','sh','dw','dh'));raw=bytes.fromhex(item['input']);buffer=C.create_string_buffer(raw);page=Page(C.addressof(buffer),0,len(raw),sw,sh,sw*3,150,150,2);out=(C.c_ubyte*(dw*dh*3))();needed=C.c_uint32();assert not lib.tw_cubic_workspace(sw,dw,3,C.byref(needed));scratch=(C.c_float*((needed.value+3)//4))()
 assert not lib.tw_cubic_enlarge8(C.byref(page),dw,dh,out,len(out),scratch,C.sizeof(scratch)) and hashlib.sha256(bytes(out)).hexdigest()==item['output_sha256'];image_vectors.extend(bytes(out))
assert len(IMAGES)==60 and len(image_vectors)==117369 and hashlib.sha256(image_vectors).hexdigest()==IMAGE_SHA
for name,raw in [('row-vectors.output',row_vectors),('RGB-vectors.output',image_vectors)]:
 p=work/name;p.write_bytes(raw);p.chmod(0o400)
collect(library.name);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-current-ARMv6-cubic-kernels-and-RGB-enlargement',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,shared_library_loaded=True,row_cases=len(ROWS),RGB_images=len(IMAGES),row_vector_sha256=ROW_SHA,RGB_vector_sha256=IMAGE_SHA,row_vectors=base64.b64encode(row_vectors).decode(),RGB_vectors=base64.b64encode(image_vectors).decode(),uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 cubic arithmetic O0/O2 and actual .so load for 394 coefficient/row cases and 60 acquired-reference RGB images; synthetic only; no sudo, USB, services, documents, Windows or VM actions')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==5
 for key,name,expected_name in [('row_vectors','row-vectors.output','original-row-vectors.bin'),('RGB_vectors','RGB-vectors.output','original-RGB-vectors.bin')]:
  raw=base64.b64decode(result.pop(key),validate=True);assert raw==(HERE/expected_name).read_bytes();(work/name).write_bytes(raw)
 binaries=work/'binaries';binaries.mkdir(mode=0o700)
 for name,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=binaries/name;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(result=result['result'],commands=5,binaries=3,retrieved_vectors_match=True)));return 0
if __name__=='__main__':raise SystemExit(main())
