"""One uid1000 ARMv6 build/run of portable pending/RESET regressions. No USB."""
from pathlib import Path
import base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_twain_pending_compat import corpus,STEMS
from test_twain_pending import CASES as PENDING_CASES
from test_twain_preview_core import CASES as PREVIEW_CASES
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    name='pending-compat-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=HERE/name;work.mkdir(mode=0o700)
    names=[str(p.relative_to(ROOT)) for p in (ROOT/'driver_reimplementation/native').glob('*.h')]
    names += ['driver_reimplementation/native/'+n+'.c' for n in STEMS]
    tests=('test_twain_pending_compat','test_twain_core','test_twain_pending','test_twain_preview_core')
    names += [n+'.c' for n in tests]
    files={n:(ROOT/n).read_bytes() for n in sorted(names)};pins={n:pin(b)['sha256'] for n,b in files.items()}
    data,wanted=corpus();files['matrix-input.txt']=data
    files['matrix-expected.txt']=(''.join(' '.join(map(str,row))+'\n' for row in wanted)).encode()
    for n,b in files.items():
        p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    prefix='\n'.join(n+'='+repr(v) for n,v in dict(NAME=name,FILES={n:base64.b64encode(zlib.compress(b)).decode() for n,b in files.items()},PINS={n:pin(b)['sha256'] for n,b in files.items()},STEMS=STEMS,TESTS=tests,PENDING=PENDING_CASES,PREVIEW=PREVIEW_CASES).items())+'\n'
    program=(prefix+r'''
import base64,hashlib,json,os,stat,struct,subprocess,time,zlib
from pathlib import Path
started=time.monotonic();os.umask(0o077)
assert os.getuid()==1000 and os.uname().machine=='armv6l'
parent=Path('/home/jamie/m1136-driver-builds');st=parent.lstat()
assert stat.S_ISDIR(st.st_mode) and st.st_uid==1000 and not st.st_mode&0o022
work=parent/NAME;work.mkdir(mode=0o700);commands=[];artifacts={}
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
for n,encoded in FILES.items():
    b=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(b)['sha256']==PINS[n]
    p=work/n;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(b)
    p.chmod(0o400)
def run(label,argv,data=None):
    r=subprocess.run(argv,input=data,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},capture_output=True,timeout=180)
    commands.append(dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr)))
    (work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
    assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr[:2000]);return r.stdout
native=work/'driver_reimplementation/native';objects=[]
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-pthread','-I'+str(native)]
for stem in STEMS:
    p=work/(stem+'.o');run('compile-'+stem,flags+['-c',str(native/(stem+'.c')),'-o',str(p)]);objects.append(str(p))
for test in TESTS:
    obj=work/(test+'.o');binary=work/test
    run('compile-'+test,flags+['-c',str(work/(test+'.c')),'-o',str(obj)])
    run('link-'+test,['/usr/bin/gcc','-pthread',*objects,str(obj),'-o',str(binary)])
    binary.chmod(0o500);b=binary.read_bytes();assert b[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',b,18)[0]==40
    artifacts[test]=dict(**pin(b),data=base64.b64encode(b).decode())
    if test=='test_twain_pending_compat':
        assert run('original-pending-matrix',[str(binary),'matrix'],(work/'matrix-input.txt').read_bytes())==(work/'matrix-expected.txt').read_bytes()
        assert run('reset-lifecycle',[str(binary),'lifecycle'])==b'24 retained RESET lifecycle cases passed\n'
    elif test=='test_twain_core':assert run('core',[str(binary)])==b'12 native TWAIN groups passed; synthetic snapshots only\n'
    elif test=='test_twain_pending':
        for case in PENDING:assert run('pending-'+case,[str(binary),case])==(case+' pending transfer ownership passed; synthetic pages only\n').encode()
    else:
        for case in PREVIEW:assert not run('preview-'+case,[str(binary),case])
assert all(pin((work/n).read_bytes())['sha256']==v for n,v in PINS.items())
result=dict(result='PASS-ARMv6-pending-compat',remote_directory=str(work),uid=os.getuid(),machine=os.uname().machine,seconds=time.monotonic()-started,commands=commands,artifacts=artifacts,source_pins=PINS,optimization='O2-production-and-fixtures',matrix_cases=720,lifecycle_cases=24,USB_opened=False,scanner_START=False,Windows_execution=False)
(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
''').encode()
    rc=exchange(work,program,scope='ordinary uid1000 portable ARMv6 O2 build and synthetic pending/RESET tests; no USB/root/service/VM/user documents')
    assert rc==0 and not (work/'ssh.stderr').read_bytes()
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']=={n:pin(b)['sha256'] for n,b in files.items()}
    for n,v in result['artifacts'].items():
        b=base64.b64decode(v.pop('data'),validate=True);assert pin(b)==v
        p=work/'binaries'/n;p.parent.mkdir(exist_ok=True);p.write_bytes(b)
    assert all(pin((ROOT/n).read_bytes())['sha256']==v for n,v in pins.items())
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('commands','artifacts','source_pins')},indent=2))
if __name__=='__main__':main()
