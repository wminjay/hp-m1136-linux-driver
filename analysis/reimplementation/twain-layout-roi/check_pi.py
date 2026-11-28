"""ARMv6 raw Layout, signed endpoint, current window and ratio regressions."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from tools.build_capture_win32 import SOURCES
import test_twain_roi as roi
import test_twain_size_ratio_window as ratio
from test_capture_win32 import STEMS,UI_CASES,fitted_ui_references
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('pi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    names=['driver_reimplementation/native/'+n for n in SOURCES]
    names += ['test_capture_win32.c','test_capture_win32.py','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_capture_size_vectors.h','test_capture_roi_vectors.h','test_twain_roi.c','test_twain_roi.py','test_twain_size_ratio_window.c','test_twain_size_ratio_window.py','test_capture_size_ratio_vectors.h']
    files={n:(ROOT/n).read_bytes() for n in names}
    for kind in ('layout','wire'):files[kind+'-input.bin'],files[kind+'-expected.bin']=roi.corpus(kind)
    files['request-input.bin'],files['request-expected.bin']=roi.request_corpus()
    refs=[]
    rows,_=fitted_ui_references();files['preview-reference.bin']=(HERE.parent/'twain-preview-sharpen/original-UI-vectors.bin').read_bytes()
    refs += [(r['case'],'--dump-ui-layout','preview-reference.bin',r['offset'],r['bytes'],r['sha256']) for r in rows]
    for stage,mode,label in (('twain-size-edit','--dump-dimensions','dimension'),('twain-size-ui','--dump-size','size')):
        rows=json.loads((HERE.parent/stage/'UI-cases.json').read_bytes());files[label+'-reference.bin']=(HERE.parent/stage/'original-UI-vectors.bin').read_bytes()
        refs += [(r['case'],mode,label+'-reference.bin',r['offset'],r['bytes'],r['sha256']) for r in rows]
    referenced={r[0] for r in refs};cases=tuple(c for c in UI_CASES if c not in referenced);assert len(refs)==760 and len(cases)==146 and len(UI_CASES)==906
    pins={n:pin(b)['sha256'] for n,b in files.items()}
    for n,b in files.items():q=work/'sources'/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
    constants=dict(FILES={n:base64.b64encode(zlib.compress(b,9)).decode() for n,b in files.items()},PINS=pins,STEMS=STEMS,ROI_STEMS=roi.STEMS,ROI_MESSAGE=roi.MESSAGE,RATIO_MESSAGE=ratio.MESSAGE,UI_CASES=cases,REFERENCES=refs,RUN_NAME='twain-layout-roi-'+work.name)
    program=('\n'.join(k+'='+repr(v) for k,v in constants.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,zlib,time
started=time.monotonic();assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');s=parent.lstat();assert stat.S_ISDIR(s.st_mode) and (s.st_uid,s.st_gid)==(1000,1000) and not s.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);commands=[];artifacts={}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
for n,encoded in FILES.items():
 raw=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(raw)['sha256']==PINS[n];p=work/n;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400)
def run(label,argv,data=None):
 r=subprocess.run(argv,input=data,capture_output=True,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=900);record=dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr));commands.append(record)
 with (work/'commands.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
 assert r.returncode==0 and not r.stderr,(label,r.returncode,r.stderr[:3000]);return r.stdout
native=work/'driver_reimplementation/native'
def compile(name,stems,source,opt,extra=()):
 p=work/name;run('compile-'+name,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',opt,*extra,'-I'+str(native),*[str(native/(s+'.c')) for s in stems],source,'-o',str(p)]);p.chmod(0o500);raw=p.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[name]=dict(**pin(raw),data=base64.b64encode(raw).decode());return str(p)
for opt in ('-O0','-O2'):
 binary=compile('roi-'+opt[1:],ROI_STEMS,'test_twain_roi.c',opt);assert run('roi-'+opt,[binary])==ROI_MESSAGE
 for kind in ('layout','wire','request'):assert run('roi-'+opt+'-'+kind,[binary,'--'+kind],(work/(kind+'-input.bin')).read_bytes())==(work/(kind+'-expected.bin')).read_bytes()
 binary=compile('ratio-'+opt[1:],STEMS,'test_twain_size_ratio_window.c',opt,('-DSW_TEST_API',));assert run('ratio-'+opt,[binary])==RATIO_MESSAGE
binary=compile('bound',STEMS,'test_capture_win32.c','-O2',('-DSW_TEST_API',))
for case in UI_CASES:run('UI-'+case,[binary,case])
for case,mode,name,offset,n,sha in REFERENCES:
 expected=(work/name).read_bytes()[offset:offset+n];assert pin(expected)['sha256']==sha;assert run('reference-'+case,[binary,case,mode])==expected
assert all(pin((work/n).read_bytes())['sha256']==h for n,h in PINS.items())
print(json.dumps(dict(result='PASS-ARMv6-raw-source-Layout-and-endpoint-integration',directory=str(work),source_pins=PINS,commands=commands,artifacts=artifacts,layout_cases_per_optimization=9360,wire_cases_per_optimization=2340,request_cases_per_optimization=780,ratio_lifecycle_optimizations=2,UI_cases=906,new_UI_special_cases=7,reference_cases=len(REFERENCES),UI_readout_snapshots=19712,UI_reference_images=240,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False,seconds=time.monotonic()-started)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='Authorized uid1000 ARMv6 O0/O2 raw source Layout/scan endpoint validation, original ratio lifecycle, all906 current UI flows and760 primary UI references. Synthetic only; no root, scanner START, USB, services, documents or VM actions.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==5 and len(result['commands'])==921
    target=work/'binaries';target.mkdir(mode=0o700)
    for n,p in result['artifacts'].items():raw=base64.b64decode(p.pop('data'),validate=True);assert pin(raw)==p;(target/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes())['sha256']==pins[n] for n in names)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
