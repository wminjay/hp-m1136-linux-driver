"""Authorized ordinary-user ARMv6 indexed math tests, no device/GDI access."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);names=['driver_reimplementation/native/'+n for n in ('twain_core.h','scan_indexed.h','scan_indexed.c')]+['test_scan_indexed.c'];files={};pins={}
 for n in names:
  raw=(ROOT/n).read_bytes();p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[n]=base64.b64encode(raw).decode();pins[n]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');ref=json.loads((HERE/'original-reference-results.json').read_bytes());cases=json.loads((HERE/'frame-cases.json').read_bytes());nearest=json.loads((HERE/'nearest-cases.json').read_bytes());palettes=json.loads((HERE/'palettes.json').read_bytes());name='palette-quantize-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nCASES='+repr(cases)+'\nMATCHES='+repr(nearest)+'\nPALETTES='+repr(palettes)+'\nEXPECTED='+repr(ref['sha256'])+'\nEXPECTED_NEAREST='+repr(ref['matcher_sha256'])+'\nRUN_NAME='+repr(name)+'\n').encode()+br'''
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
 name='indexed-'+opt[1:];run('compile-'+name,base+[opt,str(native/'scan_indexed.c'),'test_scan_indexed.c','-o',str(work/name)]);(work/name).chmod(0o500);assert run('execute-'+name,[str(work/name)])==b'22 indexed palette, cache and mode1 ownership cases passed; synthetic only\n';collect(name)
library=work/'libscan_indexed.so';run('compile-shared',base+['-O2','-shared','-fPIC',str(native/'scan_indexed.c'),'-o',str(library)]);library.chmod(0o500);collect(library.name);lib=C.CDLL(str(library))
class Pal(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
lib.ix_palette_nearest.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint32,C.c_void_p];lib.ix_dither_size.argtypes=[C.c_uint32,C.c_void_p];lib.ix_dither_init_match.argtypes=[C.c_uint32,C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];lib.ix_dither_row.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
for name in ('ix_palette_nearest','ix_dither_size','ix_dither_init_match','ix_dither_row'):getattr(lib,name).restype=C.c_uint16
palettes={}
for c in PALETTES:
 p=Pal();p.count=c['count'];raw=bytes.fromhex(c['colors']);C.memmove(C.addressof(p)+4,raw,len(raw));palettes[c['name']]=p
match_vectors=bytearray();idx=C.c_uint16()
for c in MATCHES:
 assert not lib.ix_palette_nearest(C.byref(palettes[c['palette']]),*c['rgb'],C.byref(idx)) and idx.value==c['index'];match_vectors.extend(struct.pack('<H',idx.value))
assert hashlib.sha256(match_vectors).hexdigest()==EXPECTED_NEAREST
vectors=bytearray();rows=0
for c in CASES:
 w,h=c['width'],c['height'];p=palettes[c['palette']];size=C.c_uint32();assert not lib.ix_dither_size(w,C.byref(size));state=(C.c_ubyte*size.value)();match=None
 if c.get('match'):
  table=[2 if c['match']=='forced' else 256 if c['match']=='empty-slot' else 0]*32768
  if c['match']=='sparse':table[0]=2
  match=C.create_string_buffer(struct.pack('<32768I',*table))
 before=match.raw if match else None;assert not lib.ix_dither_init_match(w,C.byref(p),match,state,len(state));source=bytes.fromhex(c['input']);out=(C.c_ubyte*w)()
 for y in range(h):
  line=source[y*w*3:(y+1)*w*3];inp=C.create_string_buffer(line);assert not lib.ix_dither_row(inp,w,out,w,state,len(state));assert inp.raw[:len(line)]==line;body=bytes(out)+bytes(state)[size.value-12*(w+2):];assert hashlib.sha256(body).hexdigest()==c['rows'][y]['sha256'];vectors.extend(body);rows+=1
 if match:assert match.raw==before
assert hashlib.sha256(vectors).hexdigest()==EXPECTED
(work/'indexed-vectors.output').write_bytes(vectors);(work/'nearest-vectors.output').write_bytes(match_vectors);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-indexed-mode1-and-nearest-vectors',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,unit_groups=22,unit_builds=2,frames=len(CASES),rows=rows,nearest_cases=len(MATCHES),shared_library_loaded=True,vector_sha256=EXPECTED,nearest_sha256=EXPECTED_NEAREST,vectors=base64.b64encode(vectors).decode(),nearest_vectors=base64.b64encode(match_vectors).decode(),uid=1000,root_invocations=0,USB_opened=False,GDI_accessed=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 indexed palette/mode1 O0/O2 ownership and boundary tests; actual .so replay of acquired rows/error arrays and nearest vectors. No sudo, USB, screen/GDI, services, user documents or Windows/VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==5
 for field,name,expected in [('vectors','indexed-vectors.output','original-indexed-vectors.bin'),('nearest_vectors','nearest-vectors.output','original-nearest.bin')]:
  raw=base64.b64decode(result.pop(field),validate=True);assert raw==(HERE/expected).read_bytes();(work/name).write_bytes(raw)
 target=work/'binaries';target.mkdir(mode=0o700)
 for n,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=target/n;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('commands','source_pins','artifacts')}));return 0
if __name__=='__main__':raise SystemExit(main())
