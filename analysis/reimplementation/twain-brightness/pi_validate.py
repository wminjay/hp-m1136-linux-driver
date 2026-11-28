"""Execute only synthetic TWAIN fixtures on the authorized Pi, ordinary uid."""
from pathlib import Path
import ast
import base64
import datetime
import hashlib
import json
import secrets
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from tools.print_pi_first_page_prepare import exchange


def main():
    tree = ast.parse((ROOT / 'tools/build_capture_win32.py').read_bytes())
    sources = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'SOURCES' for t in n.targets))
    names = ['driver_reimplementation/native/' + n for n in sources]
    names += ['test_twain_bw.c', 'test_twain_brightness.c', 'test_capture_win32.c']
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
    original = json.loads((HERE / 'original-interpolations.json').read_text())['0x27f']
    sdk = (HERE / 'original-sdk-luts.bin').read_bytes()
    payload = bytearray()
    for i, (brightness, offset, threshold) in enumerate(original):
        payload.extend(sdk[i*256:(i+1)*256])
        payload.extend(max(0, min(255, value+offset)) for value in range(256))
        payload.extend(255 if value >= threshold else 0 for value in range(256))
    expected = hashlib.sha256(payload).hexdigest()
    (work / 'vectors.expected').write_bytes(payload)
    native = ROOT / 'driver_reimplementation/native'
    args = ['/usr/bin/cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2', '-I'+str(native),
            *(str(native/(stem+'.c')) for stem in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp')),
            str(ROOT/'test_twain_brightness.c'), '-o', str(work/'host-vectors')]
    r = subprocess.run(args, capture_output=True, timeout=45)
    (work/'host-compile.stderr').write_bytes(r.stderr)
    assert r.returncode == 0, r.stderr
    r = subprocess.run([str(work/'host-vectors'), 'vectors'], capture_output=True, timeout=45)
    assert r.returncode == 0 and not r.stderr and len(r.stdout)==1536768 and hashlib.sha256(r.stdout).hexdigest()==expected
    (work/'host-vectors.output').write_bytes(r.stdout)
    (work/'host-vector-result.json').write_text(json.dumps(dict(compile_argv=args,compile_wait=0,execute_wait=0,bytes=len(r.stdout),sha256=expected,expected_from_acquired_code=True),indent=2)+'\n')
    run_name = 'twain-brightness-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3)
    program = ('FILES=' + repr(files) + '\nRUN_NAME=' + repr(run_name) + '\nEXPECTED=' + repr(expected) + '\n').encode() + br'''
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
for fixture,opt in [('brightness','-O0'),('brightness','-O2'),('bw','-O2'),('bound','-O2')]:
 name=fixture+'-'+opt[1:];binary=work/name
 sources=common+['twain_bmp'] if fixture!='bound' else ['scanner_acquire','scanner_capture_win32','scanner_usb_win32','twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp','twain_file_win32','twain_capture_win32']
 test='test_twain_'+fixture+'.c' if fixture!='bound' else 'test_capture_win32.c'
 run('compile-'+name,[*base,opt,*(str(native/(s+'.c')) for s in sources),test,'-o',str(binary)])
 binary.chmod(0o500)
 if fixture=='bound':
  for case in ('normal','short-set','missing-row','pending','multiple','bad-window','default-rgb','configured','region-gray','oversize','native-rgb','native-gray','file-rgb','file-gray','memory-bw','native-bw','file-bw','bright-gray-memory','dark-gray-memory','dark-gray-native','bright-rgb-file','dark-bw-memory','bright-bw-native','dark-rgb-memory'):
   assert run('execute-bound-'+case,[str(binary),case])==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
 elif fixture=='brightness':
  assert run('execute-'+name,[str(binary)])==b'12 TWAIN brightness groups passed; synthetic pixels only'+bytes([10])
  vectors=run('vectors-'+name,[str(binary),'vectors']);assert len(vectors)==1536768 and hashlib.sha256(vectors).hexdigest()==EXPECTED
 else:
  assert run('execute-'+name,[str(binary)])==b'10 TWAIN BW groups passed; synthetic pixels only'+bytes([10])
 raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
 artifacts[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
assert all(hashlib.sha256((work/name).read_bytes()).hexdigest()==h for name,h in pins.items())
print(json.dumps(dict(result='PASS-current-ARMv6-synthetic-TWAIN-brightness',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,driver_complete=False)),flush=True)
'''
    # The generated literal must contain actual Python byte escapes, not a
    # string with double-escaped sequences.
    program = program.replace(br"b'\\x7fELF\\x01\\x01\\x01'", br"b'\x7fELF\x01\x01\x01'")
    ast.parse(program, feature_version=(3, 11))
    rc = exchange(work, program, scope='ordinary uid1000 ARMv6 brightness capabilities, two full numerical vector runs, BW regression and 24 bound-DS fake Win32/USB scenarios; synthetic data only, no sudo, real USB, services, documents, Windows or VM actions')
    if rc:
        return rc
    result = json.loads((work / 'ssh.stdout').read_bytes())
    assert result['source_pins'] == pins and len(result['commands']) == 33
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
