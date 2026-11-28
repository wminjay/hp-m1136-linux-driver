"""Authorized uid1000 ARMv6 contrast/remap tests and frozen-vector replay."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);names=['driver_reimplementation/native/scan_contrast.h','driver_reimplementation/native/scan_contrast.c','test_scan_contrast.c'];files={};pins={}
 for n in names:
  raw=(ROOT/n).read_bytes();p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[n]=base64.b64encode(raw).decode();pins[n]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');cases=json.loads((HERE/'lut-cases.json').read_bytes());palettes=json.loads((HERE/'palette-cases.json').read_bytes());reference=json.loads((HERE/'original-reference-results.json').read_bytes());palette_ref=json.loads((HERE/'palette-reference-results.json').read_bytes());name='scan-contrast-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nCASES='+repr(cases)+'\nPALETTES='+repr(palettes)+'\nEXPECTED='+repr(reference['sha256'])+'\nPALETTE_EXPECTED='+repr(palette_ref['sha256'])+'\nRUN_NAME='+repr(name)+'\n').encode()+br'''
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
 for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
 row=dict(label=label,args=args,wait=r.returncode,seconds=time.monotonic()-start)
 for n in ('stdout','stderr'):
  raw=getattr(r,n);row[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10));assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode());return r.stdout
def collect(n):
 raw=(work/n).read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40
 artifacts[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-I'+str(native)]
for opt in ('-O0','-O2'):
 name='contrast-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt,str(native/'scan_contrast.c'),'test_scan_contrast.c','-o',str(binary)]);binary.chmod(0o500)
 assert run('execute-'+name,[str(binary)])==b'9 scan contrast and scalar remap groups passed; synthetic data only\n';collect(name)
library=work/'libscan_contrast.so';run('compile-shared',base+['-O2','-shared','-fPIC',str(native/'scan_contrast.c'),'-o',str(library)]);library.chmod(0o500);lib=C.CDLL(str(library));lib.sc_contrast_table.argtypes=[C.c_int32,C.c_uint32,C.c_void_p,C.c_uint32];lib.sc_signed_lut.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32];lib.sc_remap_palette4.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
vectors=bytearray()
for c in CASES:
 out=(C.c_uint32*c['entries'])();assert not lib.sc_contrast_table(c['contrast'],c['entries'],out,c['entries'])
 if c['signed']:assert not lib.sc_signed_lut(out,c['entries'],c['entries'])
 raw=bytes(out);assert len(raw)==c['bytes'] and hashlib.sha256(raw).hexdigest()==c['sha256'];vectors.extend(raw)
assert hashlib.sha256(vectors).hexdigest()==EXPECTED
palette_vectors=bytearray()
for c in PALETTES:
 source=bytes.fromhex(c['input']);expected=bytes.fromhex(c['output']);table=(C.c_uint32*256)();assert not lib.sc_contrast_table(c['contrast'],256,table,256);inp=C.create_string_buffer(source);out=(C.c_ubyte*len(source))();assert not lib.sc_remap_palette4(inp,c['colors'],table,c['channel'],out,len(out)) and bytes(out)==expected
 inplace=C.create_string_buffer(source);assert not lib.sc_remap_palette4(inplace,c['colors'],table,c['channel'],inplace,len(source)) and inplace.raw[:len(source)]==expected;palette_vectors.extend(expected)
assert hashlib.sha256(palette_vectors).hexdigest()==PALETTE_EXPECTED
for n,raw in [('lut-vectors.output',vectors),('palette-vectors.output',palette_vectors)]:p=work/n;p.write_bytes(raw);p.chmod(0o400)
collect(library.name);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-current-ARMv6-contrast-remap-and-shared-library',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,LUT_tables=len(CASES),palette_cases=len(PALETTES),palette_calls=2*len(PALETTES),shared_library_loaded=True,vector_sha256=EXPECTED,palette_sha256=PALETTE_EXPECTED,vectors=base64.b64encode(vectors).decode(),palette_vectors=base64.b64encode(palette_vectors).decode(),uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 contrast/remap O0/O2 tests and actual .so replay of 2169 synthetic LUTs and 168 palette cases; no sudo, USB, services, user documents, Windows or VM changes')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==5
 for n,key,expected in [('lut-vectors.output','vectors','original-luts.bin'),('palette-vectors.output','palette_vectors','original-palettes.bin')]:
  raw=base64.b64decode(result.pop(key),validate=True);assert raw==(HERE/expected).read_bytes();(work/n).write_bytes(raw)
 directory=work/'binaries';directory.mkdir(mode=0o700)
 for n,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=directory/n;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')}));return 0
if __name__=='__main__':raise SystemExit(main())
