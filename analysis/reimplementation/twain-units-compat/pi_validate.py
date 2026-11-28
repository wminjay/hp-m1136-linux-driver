"""Execute only synthetic TWAIN fixtures on the authorized Pi, ordinary uid."""
from pathlib import Path
import ast
import base64
import datetime
import hashlib
import json
import secrets
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from tools.print_pi_first_page_prepare import exchange


def main():
    tree = ast.parse((ROOT / 'tools/build_capture_win32.py').read_bytes())
    sources = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'SOURCES' for t in n.targets))
    names = ['driver_reimplementation/native/' + n for n in sources]
    names += ['test_twain_cap_units.c', 'test_twain_units.c', 'test_capture_win32.c']
    work = HERE / 'pi-native'
    work.mkdir(mode=0o700)
    files = {}
    for name in names:
        raw = (ROOT / name).read_bytes()
        p = work / 'sources' / name
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        p.write_bytes(raw)
        files[name] = base64.b64encode(raw).decode()
    pins = {n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest() for n in names}
    (work / 'source-pins.json').write_text(json.dumps(pins, indent=2) + '\n')
    run_name = 'twain-units-compat-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3)
    cases=json.loads((HERE/'path-cases.json').read_text());expected=json.loads((HERE/'original-reference-results.json').read_text())
    program = ('FILES=' + repr(files) + '\nRUN_NAME=' + repr(run_name) + '\nCASES='+repr(cases)+'\nSELECTOR_SHA='+repr(expected['selector_sha256'])+'\nDESCRIPTOR_SHA='+repr(expected['descriptor_sha256'])+'\n').encode() + br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,time
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat()
assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={}
for name,encoded in FILES.items():
 p=work/name;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 raw=base64.b64decode(encoded,validate=True)
 with p.open('xb') as stream:stream.write(raw)
 p.chmod(0o400);pins[name]=hashlib.sha256(raw).hexdigest()
def run(label,args):
 begin=time.monotonic();r=subprocess.run(args,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
 for name in ('stdout','stderr'):(work/(label+'.'+name)).write_bytes(getattr(r,name))
 row=dict(label=label,args=args,wait=r.returncode,seconds=time.monotonic()-begin)
 for name in ('stdout','stderr'):
  raw=getattr(r,name);row[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10))
 assert r.returncode==0 and not r.stderr,(label,r.returncode,r.stderr.decode())
 return r.stdout
native=work/'driver_reimplementation/native'
base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)]
common=['twain_core','twain_scan_settings','twain_dib','twain_file']
for fixture,opt in [('cap_units','-O0'),('cap_units','-O2'),('units','-O2'),('bound','-O2')]:
 name=fixture+'-'+opt[1:];binary=work/name
 sources=common+['twain_bmp'] if fixture!='bound' else ['scanner_acquire','scanner_capture_win32','scanner_usb_win32','twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp','twain_file_win32','twain_capture_win32']
 test='test_twain_'+fixture+'.c' if fixture!='bound' else 'test_capture_win32.c'
 run('compile-'+name,[*base,opt,*(str(native/(s+'.c')) for s in sources),test,'-o',str(binary)])
 binary.chmod(0o500)
 if fixture=='bound':
  for case in ('normal','short-set','missing-row','pending','multiple','bad-window','default-rgb','configured','region-gray','oversize','native-rgb','native-gray','file-rgb','file-gray','memory-bw','native-bw','file-bw','bright-gray-memory','dark-gray-memory','dark-gray-native','bright-rgb-file','dark-bw-memory','bright-bw-native','dark-rgb-memory','unit-regular','unit-office','unit-path-fail','unit-path-long','unit-explicit'):
   assert run('execute-bound-'+case,[str(binary),case])==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
 elif fixture=='cap_units':
  assert run('execute-'+name,[str(binary)])==b'10 TWAIN unit compatibility groups passed; synthetic inputs only'+bytes([10])
 else:
  assert run('execute-'+name,[str(binary)])==b'12 TWAIN unit groups passed; synthetic snapshot only'+bytes([10])
 raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
 artifacts[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
import ctypes as C
library=work/'libtwain_unit_contract.so'
run('compile-shared',base+['-O2','-shared','-fPIC',*(str(native/(n+'.c')) for n in common),'test_twain_cap_units.c','-o',str(library)])
library.chmod(0o500);lib=C.CDLL(str(library))
lib.tw_scan_units_application_container.argtypes=[C.c_void_p,C.c_uint32]
lib.cap_units_get.argtypes=[C.c_uint16,C.c_uint16,C.c_uint16,C.c_uint16,C.c_void_p];lib.cap_units_get.restype=C.c_uint32
selections=bytearray();vectors=bytearray();out=(C.c_ubyte*26)()
for index,name in enumerate(CASES):
 raw=name.encode('utf-16-le');buffer=C.create_string_buffer(raw+bytes([0,0]));selected=lib.tw_scan_units_application_container(buffer,len(raw)//2);assert selected in (4,5)
 selections.extend(struct.pack('<H',selected))
 if index<96:
  for unit in range(6):
   for preferred in (0,3,4,5,65535):
    for message in (1,2,3):
     result=lib.cap_units_get(unit,preferred,selected,message,out);kind=result>>16;size=result&65535
     assert (kind,size) in ((4,26),(5,6));vectors.extend(struct.pack('<HH',kind,size)+bytes(out[:size])+bytes(28-size))
assert len(selections)==2000 and len(vectors)==276480 and hashlib.sha256(selections).hexdigest()==SELECTOR_SHA and hashlib.sha256(vectors).hexdigest()==DESCRIPTOR_SHA
(work/'selectors.output').write_bytes(selections);(work/'descriptors.output').write_bytes(vectors)
raw=library.read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40
artifacts[library.name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
assert all(hashlib.sha256((work/name).read_bytes()).hexdigest()==h for name,h in pins.items())
print(json.dumps(dict(result='PASS-current-ARMv6-unit-contract-and-shared-library',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,shared_library_loaded=True,selector_paths=1000,selector_sha256=SELECTOR_SHA,descriptor_cases=8640,descriptor_sha256=DESCRIPTOR_SHA,uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,driver_complete=False)),flush=True)
'''
    # The generated literal must contain actual Python byte escapes, not a
    # string with double-escaped sequences.
    program = program.replace(br"b'\\x7fELF\\x01\\x01\\x01'", br"b'\x7fELF\x01\x01\x01'")
    ast.parse(program, feature_version=(3, 11))
    rc = exchange(work, program, scope='ordinary uid1000 ARMv6 unit contract O0/O2, legacy-unit regression, 29 bound fake-API scenarios and actual .so load for 1000 process-name paths/8640 packed containers; synthetic only; no sudo, real USB, services, documents, Windows or VM actions')
    if rc:
        return rc
    result = json.loads((work / 'ssh.stdout').read_bytes())
    assert result['source_pins'] == pins and len(result['commands']) == 37
    collected = work / 'binaries'
    collected.mkdir(mode=0o700)
    for name, item in result['artifacts'].items():
        raw = base64.b64decode(item.pop('data'), validate=True)
        assert len(raw) == item['bytes'] and hashlib.sha256(raw).hexdigest() == item['sha256']
        assert raw[:7] == b'\x7fELF\x01\x01\x01' and int.from_bytes(raw[18:20], 'little') == 40
        p = collected / name
        p.write_bytes(raw)
        p.chmod(0o400)
    (work / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(result=result['result'], commands=len(result['commands']), binaries=len(result['artifacts']))))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
