"""ARMv6 compensation/preview/viewport plus affected UI and final references."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from tools.build_capture_win32 import SOURCES
import test_scan_preview_sharpen as level,test_scan_preview_pipeline as preview,test_scan_preview as viewport
from test_capture_win32 import STEMS as BOUND_STEMS,UI_CASES,fitted_ui_references
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('pi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    tests=('test_scan_preview_sharpen','test_scan_preview_pipeline','test_scan_preview','test_capture_win32');names=['driver_reimplementation/native/'+n for n in SOURCES]+[n+ext for n in tests for ext in ('.c','.py')]+['test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','tools/build_capture_win32.py'];files={n:(ROOT/n).read_bytes() for n in names}
    for label,make in [('levels',level.corpus),('legacy',preview.corpus),('master',preview.master_corpus),('zoom',viewport.zoom_corpus)]:files[label+'-input.bin'],files[label+'-expected.bin']=make()
    ui_rows,ui_gold=fitted_ui_references();files['UI-reference.bin']=(HERE/'original-UI-vectors.bin').read_bytes();references=[(r['case'],'--dump-ui-layout','UI-reference.bin',r['offset'],r['bytes'],r['sha256']) for r in ui_rows]
    for label,folder in [('ordered',HERE.parent/'twain-edit-pipeline'),('saturation',HERE.parent/'twain-saturation')]:
        rows=json.loads((folder/('capture-cases.json' if label=='ordered' else 'pipeline-cases.json')).read_bytes());wire=(folder/('original-capture-vectors.bin' if label=='ordered' else 'original-pipeline-vectors.bin')).read_bytes();files[label+'-reference.bin']=wire
        for r in rows:
            if r['mode']=='--dump-orientation':references.append((r['case'],r['mode'],label+'-reference.bin',r['offset'],r['bytes'],r['sha256']))
    pins={n:pin(b)['sha256'] for n,b in files.items()}
    for n,b in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    constants=dict(FILES={n:base64.b64encode(zlib.compress(b,9)).decode() for n,b in files.items()},PINS=pins,PREVIEW_STEMS=preview.STEMS,VIEWPORT_STEMS=tuple(n[:-2] for n in viewport.SOURCES),BOUND_STEMS=BOUND_STEMS,UI_CASES=UI_CASES,REFERENCES=references,MESSAGES={'levels':level.MESSAGE,'master':preview.MESSAGE,'zoom':b'18 preview fit, shrink, preparation and ownership groups passed; synthetic only\n'},RUN_NAME='twain-preview-sharpen-'+work.name)
    program=('\n'.join(k+'='+repr(v) for k,v in constants.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,zlib,time
start=time.monotonic();assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);commands=[];artifacts={}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
for n,encoded in FILES.items():
 raw=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(raw)['sha256']==PINS[n];p=work/n;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400)
def run(label,argv,data=None):
 r=subprocess.run(argv,input=data,capture_output=True,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=360);record=dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr));commands.append(record)
 with (work/'commands.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
 assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr[:2000]);return r.stdout
native=work/'driver_reimplementation/native'
def compile(name,stems,source,opt,extra=()):
 binary=work/name;run('compile-'+name,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',opt,*extra,'-I'+str(native),*[str(native/(n+'.c')) for n in stems],source,'-o',str(binary)]);binary.chmod(0o500);raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[name]=dict(**pin(raw),data=base64.b64encode(raw).decode());return str(binary)
for opt in ('-O0','-O2'):
 for label,stems,source in [('levels',('scan_preview_sharpen',),'test_scan_preview_sharpen.c'),('master',PREVIEW_STEMS,'test_scan_preview_pipeline.c'),('zoom',VIEWPORT_STEMS,'test_scan_preview.c')]:
  name=label+'-'+opt[1:];binary=compile(name,stems,source,opt);assert run(name,[binary])==MESSAGES[label]
  for data_name,mode in ([('levels','--vectors')] if label=='levels' else [('legacy','--vectors'),('master','--vectors')] if label=='master' else [('zoom','--zoom')]):
   assert run(name+'-'+data_name,[binary,mode],(work/(data_name+'-input.bin')).read_bytes())==(work/(data_name+'-expected.bin')).read_bytes()
bound=compile('bound',BOUND_STEMS,'test_capture_win32.c','-O2',('-DSW_TEST_API',))
for case in UI_CASES:run('UI-'+case,[bound,case])
for case,mode,name,offset,n,sha in REFERENCES:
 expected=(work/name).read_bytes()[offset:offset+n];assert pin(expected)['sha256']==sha;assert run('reference-'+case,[bound,case,mode])==expected
assert all(pin((work/n).read_bytes())['sha256']==p for n,p in PINS.items());(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');print(json.dumps(dict(result='PASS-ARMv6-fit-before-edit-preview-and-compensation',directory=str(work),source_pins=PINS,commands=commands,artifacts=artifacts,compensation_cases_per_optimization=37710,master_cases_per_optimization=1920,legacy_preview_cases_per_optimization=768,viewport_cases_per_optimization=1500,UI_cases=len(UI_CASES),reference_images=len(REFERENCES),root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False,seconds=time.monotonic()-start)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='User-authorized ordinary uid1000 Pi ARMv6 O0/O2 original preview height/sqrt compensation, master preview and SDK viewport decisions, affected UI lifecycle and original pixel/draw/final reference bytes. Synthetic only; no sudo, USB/scanner START, services, documents or VM actions.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==7;target=work/'binaries';target.mkdir(mode=0o700)
    for n,p in result['artifacts'].items():raw=base64.b64decode(p.pop('data'),validate=True);assert pin(raw)==p;(target/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes())['sha256']==pins[n] for n in names);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
