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
    stems = ('twain_core', 'twain_scan_settings', 'twain_dib', 'twain_file',
             'twain_bmp', 'twain_file_win32')
    names = ['driver_reimplementation/native/' + s + ext
             for s in stems for ext in ('.h', '.c')]
    names += ['driver_reimplementation/native/scanner_win32_api.h']
    names += ['test_twain_' + s + '.c' for s in
              ('units', 'core', 'scan_settings', 'native', 'file')]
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
    run_name = 'twain-units-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3)
    program = ('FILES=' + repr(files) + '\nRUN_NAME=' + repr(run_name) + '\n').encode() + br'''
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
 begin=time.monotonic();r=subprocess.run(args,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=60)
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
for fixture,opt in [('units','-O0'),('units','-O2'),('core','-O2'),('scan_settings','-O2'),('native','-O2'),('file','-O2')]:
 name=fixture+'-'+opt[1:];binary=work/name
 sources=common+(['twain_bmp','twain_file_win32'] if fixture=='file' else [])
 run('compile-'+name,[*base,opt,*(str(native/(s+'.c')) for s in sources),'test_twain_'+fixture+'.c','-o',str(binary)])
 binary.chmod(0o500)
 if fixture=='file':
  for case in ('normal','short','write-fail','zero-write','overcount','create-fail','close-fail','alloc-fail','temp-path-fail','temp-name-fail','convert-fail','prepare-close-fail','free-fail','partial-fail','row-fail'):
   assert run('execute-file-'+case,[str(binary),case])==(case+' file transfer passed; synthetic API only'+chr(10)).encode()
 else:
  expected={'units':'12 TWAIN unit groups passed; synthetic snapshot only','core':'12 native TWAIN groups passed; synthetic snapshots only','scan_settings':'12 TWAIN scan settings groups passed; no device I/O','native':'12 TWAIN native DIB groups passed; synthetic snapshots only'}[fixture]
  assert run('execute-'+name,[str(binary)])==(expected+chr(10)).encode()
 raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
 artifacts[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
assert all(hashlib.sha256((work/name).read_bytes()).hexdigest()==h for name,h in pins.items())
print(json.dumps(dict(result='PASS-current-ARMv6-synthetic-TWAIN',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,driver_complete=False)),flush=True)
'''
    # The generated literal must contain actual Python byte escapes, not a
    # string with double-escaped sequences.
    program = program.replace(br"b'\\x7fELF\\x01\\x01\\x01'", br"b'\x7fELF\x01\x01\x01'")
    ast.parse(program, feature_version=(3, 11))
    rc = exchange(work, program, scope='ordinary uid1000 ARMv6 native TWAIN unit/ROI/core/DIB/file fake-API execution; synthetic snapshots only, no sudo/USB/services/documents/Windows or VM action')
    if rc:
        return rc
    result = json.loads((work / 'ssh.stdout').read_bytes())
    assert result['source_pins'] == pins and len(result['commands']) == 26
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
