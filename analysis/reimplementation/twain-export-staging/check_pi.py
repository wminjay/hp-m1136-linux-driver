"""One ordinary-user ARMv6 build and synthetic retained-export qualification."""
from pathlib import Path
import argparse,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_capture_win32 import STEMS
from test_twain_export_staging import corpus,CASES
from test_twain_preview_core import CASES as CORE_CASES
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--reuse-objects',type=Path);args=parser.parse_args()
    name='export-staging-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=HERE/name;work.mkdir(mode=0o700)
    names={str(p.relative_to(ROOT)) for p in (ROOT/'driver_reimplementation/native').glob('*.h')}
    names.update('driver_reimplementation/native/'+n+'.c' for n in STEMS)
    names.update(('test_twain_export_staging.c','test_twain_preview_transfer.c','test_twain_multi_preview.c','test_scan_live_provider.c','test_capture_win32.c','test_twain_preview_core.c','test_twain_preview_transfer.py','test_capture_win32.py'))
    names.update(p.name for p in ROOT.glob('test_capture_*vectors.h'))
    names.update('analysis/reimplementation/scan-live-provider/'+n for n in ('legacy-provider-references.json','legacy-provider-references.bin'))
    files={n:(ROOT/n).read_bytes() for n in sorted(names)};local_pins={n:pin(b)['sha256'] for n,b in files.items()}
    data,wanted=corpus();files['invalid-input.txt']=data;files['invalid-expected.txt']=(''.join(' '.join(map(str,row))+'\n' for row in wanted)).encode()
    reuse=None
    if args.reuse_objects:
        p=args.reuse_objects.resolve();assert p.parent.parent==HERE
        previous=json.loads(p.read_bytes());assert previous['optimization']=='production-O2-fixture-O0'
        changed={n for n,sha in previous['source_pins'].items() if n.startswith('driver_reimplementation/native/') and pin(files[n])['sha256']!=sha}
        assert changed=={'driver_reimplementation/native/twain_core.c'},changed
        reuse=dict(directory=previous['remote_directory'],source_pins=previous['source_pins'],objects=previous['native_objects'])
    for n,b in files.items():
        p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    prefix='\n'.join(n+'='+repr(v) for n,v in dict(NAME=name,FILES={n:base64.b64encode(zlib.compress(b)).decode() for n,b in files.items()},PINS={n:pin(b)['sha256'] for n,b in files.items()},STEMS=STEMS,CASES=CASES,CORE=CORE_CASES,REUSE=reuse).items())+'\n'
    program=(prefix+r'''
import base64,hashlib,importlib.util,json,os,stat,struct,subprocess,sys,time,zlib
from pathlib import Path
started=time.monotonic();os.umask(0o077)
assert os.getuid()==1000 and os.uname().machine=='armv6l'
parent=Path('/home/jamie/m1136-driver-builds');st=parent.lstat()
assert stat.S_ISDIR(st.st_mode) and st.st_uid==1000 and not st.st_mode&0o022
work=parent/NAME;work.mkdir(mode=0o700);commands=[];artifacts={};objects={}
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
for n,encoded in FILES.items():
    b=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(b)['sha256']==PINS[n]
    p=work/n;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(b)
    p.chmod(0o400)
def run(label,argv,data=None):
    r=subprocess.run(argv,input=data,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},capture_output=True,timeout=1200)
    commands.append(dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr)))
    (work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
    assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr[:3000]);return r.stdout
native=work/'driver_reimplementation/native';flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-DSW_TEST_API','-pthread','-I'+str(native)];reused=[]
if REUSE:
    prior=Path(REUSE['directory']);assert prior.parent==parent
    for n,sha in REUSE['source_pins'].items():
        if n.startswith('driver_reimplementation/native/') and n!='driver_reimplementation/native/twain_core.c':
            assert PINS[n]==sha and pin((prior/n).read_bytes())['sha256']==sha,n
for stem in STEMS:
    obj=work/(stem+'.o')
    if REUSE and stem!='twain_core':
        old=prior/(stem+'.o');st=old.lstat();assert stat.S_ISREG(st.st_mode) and st.st_uid==1000
        b=old.read_bytes();assert pin(b)==REUSE['objects'][stem];obj.write_bytes(b);reused.append(stem)
    else:run('compile-'+stem,flags+['-O2','-c',str(native/(stem+'.c')),'-o',str(obj)])
    obj.chmod(0o400);objects[stem]=str(obj)
def binary(name,stems,source):
    obj=work/(name+'-fixture.o');out=work/name
    run('fixture-'+name,flags+['-O0','-c',str(work/source),'-o',str(obj)])
    run('link-'+name,['/usr/bin/gcc','-pthread',*[objects[n] for n in stems],str(obj),'-o',str(out)])
    out.chmod(0o500);b=out.read_bytes();assert b[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',b,18)[0]==40
    artifacts[name]=dict(**pin(b),data=base64.b64encode(b).decode());return str(out)
sys.path.insert(0,str(work));spec=importlib.util.spec_from_file_location('transfer_reference',work/'test_twain_preview_transfer.py');reference=importlib.util.module_from_spec(spec);spec.loader.exec_module(reference);gold=reference.references()
out=binary('export-staging',STEMS,'test_twain_export_staging.c')
assert run('original-invalid-headers',[out,'--invalid'],(work/'invalid-input.txt').read_bytes())==(work/'invalid-expected.txt').read_bytes()
for case in CASES:
    raw=run('staging-'+'-'.join(case),[out,*case])
    if case[0]=='clear-fail':assert not raw
    else:reference.check_pixels(raw,int(case[1]),int(case[2]),'normal',gold)
out=binary('preview-core',('twain_core','twain_scan_settings','twain_dib','twain_file','twain_publication'),'test_twain_preview_core.c')
for case in CORE:assert not run('core-'+case,[out,case])
assert all(pin((work/n).read_bytes())['sha256']==v for n,v in PINS.items())
result=dict(result='PASS-ARMv6-export-staging',remote_directory=str(work),uid=os.getuid(),machine=os.uname().machine,seconds=time.monotonic()-started,commands=commands,artifacts=artifacts,source_pins=PINS,native_objects={n:pin(Path(p).read_bytes()) for n,p in objects.items()},reused_native_objects=reused,object_reuse_basis=REUSE,optimization='production-O2-fixture-O0',invalid_header_cases=288,cancel_precedence_cases=12,preflight_cases=300,bound_cases=len(CASES),core_cases=len(CORE),USB_opened=False,scanner_START=False,Windows_execution=False)
(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
''').encode()
    rc=exchange(work,program,scope='ordinary uid1000 ARMv6 O2 production build and synthetic export/INFO/pending tests only; no root/USB/service/VM/user documents')
    assert rc==0 and not (work/'ssh.stderr').read_bytes();result=json.loads((work/'ssh.stdout').read_bytes())
    assert result['source_pins']=={n:pin(b)['sha256'] for n,b in files.items()}
    for n,v in result['artifacts'].items():
        b=base64.b64decode(v.pop('data'),validate=True);assert pin(b)==v;p=work/'binaries'/n;p.parent.mkdir(exist_ok=True);p.write_bytes(b)
    assert all(pin((ROOT/n).read_bytes())['sha256']==v for n,v in local_pins.items())
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('commands','artifacts','source_pins','native_objects','object_reuse_basis','reused_native_objects')},indent=2))
if __name__=='__main__':main()
