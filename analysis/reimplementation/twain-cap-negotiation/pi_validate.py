"""Ordinary uid Pi model validation; no hardware, services or user documents."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange

def main():
    tree=ast.parse((ROOT/'tools/build_capture_win32.py').read_bytes())
    stems=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SOURCES' for t in n.targets))
    names=['driver_reimplementation/native/'+n for n in stems]
    names+=['test_twain_'+n+'.c' for n in ('cap_negotiation','units','scan_settings','bw')]+['test_capture_win32.c']
    work=HERE/'pi-native';work.mkdir(mode=0o700);files={};pins={}
    for name in names:
        raw=(ROOT/name).read_bytes();p=work/'sources'/name;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);p.write_bytes(raw)
        files[name]=base64.b64encode(raw).decode();pins[name]=hashlib.sha256(raw).hexdigest()
    (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n')
    run_name='twain-cap-negotiation-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    cases=json.loads((HERE/'cases.json').read_text());expected=json.loads((HERE/'original-reference-results.json').read_text())
    tree=ast.parse((ROOT/'test_capture_win32.py').read_bytes());bound=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CASES' for t in n.targets))
    program=('FILES='+repr(files)+'\nRUN_NAME='+repr(run_name)+'\nCASES='+repr(cases)+'\nBOUND='+repr(bound)+'\nEXPECTED_SHA='+repr(expected['core_sha256'])+'\n').encode()+br'''
from pathlib import Path
import base64,ctypes as C,hashlib,json,os,stat,struct,subprocess,time
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat()
assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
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
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10))
 assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode())
 return r.stdout
def collect(name):
 p=work/name;raw=p.read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40
 artifacts[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
native=work/'driver_reimplementation/native'
base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)]
common=['twain_core','twain_scan_settings','twain_dib','twain_file']
for fixture,opt in [('cap_negotiation','-O0'),('cap_negotiation','-O2'),('units','-O2'),('scan_settings','-O2'),('bw','-O2'),('bound','-O2')]:
 name=fixture+'-'+opt[1:];binary=work/name
 sources=common+['twain_bmp'] if fixture!='bound' else ['scanner_acquire','scanner_capture_win32','scanner_usb_win32','twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp','twain_file_win32','twain_capture_win32']
 test='test_twain_'+fixture+'.c' if fixture!='bound' else 'test_capture_win32.c'
 run('compile-'+name,base+[opt]+[str(native/(n+'.c')) for n in sources]+[test,'-o',str(binary)]);binary.chmod(0o500)
 if fixture=='bound':
  for case in BOUND:assert run('execute-bound-'+case,[str(binary),case])==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
 else:
  wanted={'cap_negotiation':'10 TWAIN capability negotiation groups passed; synthetic inputs only','units':'12 TWAIN unit groups passed; synthetic snapshot only','scan_settings':'12 TWAIN scan settings groups passed; no device I/O','bw':'10 TWAIN BW groups passed; synthetic pixels only'}[fixture]
  assert run('execute-'+name,[str(binary)])==(wanted+chr(10)).encode()
 collect(name)
library=work/'libtwain_cap_contract.so'
run('compile-shared',base+['-O2','-shared','-fPIC']+[str(native/(n+'.c')) for n in common]+['test_twain_cap_negotiation.c','-o',str(library)])
library.chmod(0o500);lib=C.CDLL(str(library));lib.cap_neg_step.argtypes=[C.c_uint16]*3+[C.c_void_p,C.c_void_p];lib.cap_neg_step.restype=C.c_uint32;lib.cap_neg_state.argtypes=[C.c_void_p]
out=(C.c_ubyte*64)();state=(C.c_uint32*9)();vectors=bytearray();operations=0
for actions in CASES:
 lib.cap_neg_open()
 for cap,msg,preferred,encoded in actions:
  raw=bytes.fromhex(encoded);buffer=C.create_string_buffer(raw) if raw else None;rc=lib.cap_neg_step(cap,msg,preferred,buffer,out);lib.cap_neg_state(state)
  vectors.extend(struct.pack('<I',rc)+bytes(out)+struct.pack('<9I',*state));operations+=1
assert operations==4284 and len(vectors)==445536 and hashlib.sha256(vectors).hexdigest()==EXPECTED_SHA
p=work/'capability-vectors.output';p.write_bytes(vectors);p.chmod(0o400);collect(library.name)
assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-current-ARMv6-capability-contract-and-shared-library',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,shared_library_loaded=True,sessions=len(CASES),operations=operations,vector_sha256=EXPECTED_SHA,vectors=base64.b64encode(vectors).decode(),uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,driver_complete=False)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 capability contract O0/O2, existing units/settings/BW regression, 30 bound fake-API cases and .so load for 153 sessions/4284 operations; synthetic only; no sudo, USB, services, documents, Windows or VM mutation')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==42
    vectors=base64.b64decode(result.pop('vectors'),validate=True);assert vectors==(HERE/'core-vectors.bin').read_bytes()==(HERE/'original-projected-vectors.bin').read_bytes();(work/'capability-vectors.output').write_bytes(vectors)
    binaries=work/'binaries';binaries.mkdir(mode=0o700)
    for name,item in result['artifacts'].items():
        raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256']
        p=binaries/name;p.write_bytes(raw);p.chmod(0o400)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(result=result['result'],commands=len(result['commands']),binaries=len(result['artifacts']),operations=result['operations'],vectors_byte_identical=True)))
    return 0
if __name__=='__main__':raise SystemExit(main())
