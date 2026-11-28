"""Upload source and run only API-replacement fixtures as the ordinary Pi user."""
from pathlib import Path
import ast
import base64
import datetime
import hashlib
import json
import re
import secrets
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_language_monitor_context import SOURCES as CONTEXT_SOURCES, CASES as CONTEXT_CASES
from test_language_monitor_factory import SOURCES as FACTORY_SOURCES, CASES as FACTORY_CASES
from test_language_monitor_ipc import SOURCES as IPC_SOURCES, CASES as IPC_CASES

HERE = Path(__file__).resolve().parent
NATIVE = ROOT/'driver_reimplementation/native'


def main():
    groups = [('context', CONTEXT_SOURCES, CONTEXT_CASES),
              ('ipc', IPC_SOURCES, IPC_CASES),
              ('factory', FACTORY_SOURCES, FACTORY_CASES)]
    paths = {}

    def add(path):
        path = path.resolve()
        assert path.is_relative_to(ROOT) and path.suffix in ('.c', '.h')
        if path.name in paths:
            assert paths[path.name] == path
            return
        paths[path.name] = path
        for name in re.findall(r'^\s*#\s*include\s+"([^"]+)"', path.read_text(), re.M):
            found = [p for p in (path.parent/name, NATIVE/name) if p.is_file()]
            assert found, (path, name)
            add(found[0])

    for label, sources, cases in groups:
        for name in sources:
            add(NATIVE/name)
        add(ROOT/('test_language_monitor_'+label+'.c'))
    work = HERE/'pi-model-v3'
    work.mkdir(mode=0o700)
    snapshots = work/'sources'
    snapshots.mkdir(mode=0o700)
    files = {}
    for name, path in sorted(paths.items()):
        data = path.read_bytes()
        (snapshots/name).write_bytes(data)
        files[name] = base64.b64encode(data).decode()
    source_pins = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in paths.values()}
    (work/'source-pins.json').write_text(json.dumps(source_pins, indent=2)+'\n')
    run_name = 'lm-context-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    program = ('FILES='+repr(files)+'\nGROUPS='+repr(groups)+'\nRUN_NAME='+repr(run_name)+'\n').encode()+br'''
import base64,hashlib,json,os,stat,struct,subprocess,time
from pathlib import Path
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat()
assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700,exist_ok=False);pins={};commands=[];artifacts={}
for name,encoded in FILES.items():
 assert Path(name).name==name
 data=base64.b64decode(encoded,validate=True);p=work/name
 with p.open('xb') as stream:stream.write(data)
 p.chmod(0o400);pins[name]=hashlib.sha256(data).hexdigest()
env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
def run(label,args,limit):
 started=time.monotonic();r=subprocess.run(args,cwd=work,env=env,stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=limit)
 for stream in ('stdout','stderr'):(work/(label+'.'+stream)).write_bytes(getattr(r,stream))
 row=dict(label=label,args=args,wait=r.returncode,seconds=time.monotonic()-started)
 for stream in ('stdout','stderr'):
  data=getattr(r,stream);row[stream]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),base64=base64.b64encode(data).decode())
 commands.append(row)
 (work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10))
 assert r.returncode==0 and not r.stderr,(label,r.returncode,r.stderr.decode(errors='replace'))
 return r.stdout
run('compiler',['/usr/bin/gcc','--version'],30)
for label,sources,cases in GROUPS:
 for optimization in ('-O0','-O2'):
  suffix=label+'-'+optimization[1:];binary=work/suffix
  args=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-pthread','-ffp-contract=off',optimization,'-g0','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard',*sources,'test_language_monitor_'+label+'.c','-o',str(binary)]
  run('compile-'+suffix,args,180);binary.chmod(0o500)
  undefined=run('imports-'+suffix,['/usr/bin/nm','-D','--undefined-only',str(binary)],30).decode()
  assert not any(name in undefined for name in ('libusb','hpmud','sane_','open@','open64@','socket@','connect@','system@','popen@'))
  artifacts[suffix]=dict(bytes=binary.stat().st_size,sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
  for case in cases:
   raw=run(suffix+'-'+case,[str(binary),case],45)
   if label=='context':assert json.loads(raw)['case']==case
   else:assert raw==(case+' language monitor '+('IPC' if label=='ipc' else label)+' passed; '+('pthread pipe model only' if label=='ipc' else 'synthetic spooler only')+chr(10)).encode()
assert all(hashlib.sha256((work/name).read_bytes()).hexdigest()==pin for name,pin in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-32bit-API-replacement-models',directory=str(work),source_pins=pins,
 pointer_bytes=4,uid=1000,commands=commands,artifacts=artifacts,root_invocations=0,USB_opened=False,
 services_modified=False,Windows_API_execution=False,driver_complete=False)),flush=True)
'''
    ast.parse(program, feature_version=(3,11))
    return exchange(work, program, scope='ordinary uid1000 source-only pthread/Windows-API replacement fixtures, six GCC O0/O2 builds; no sudo, USB backend, real printer/spooler API, service changes, Windows PE execution or document access')


if __name__ == '__main__':
    raise SystemExit(main())
