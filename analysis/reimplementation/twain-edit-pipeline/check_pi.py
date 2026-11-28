"""Ordinary uid1000 ARMv6 math and bound synthetic integration, append-only logs."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from tools.build_capture_win32 import SOURCES
import test_scan_edit_pipeline as ep,test_scan_preview_pipeline as sp,test_scan_sharpen as sh,test_scan_sharpen_indexed as si,test_scan_edit_order as eo
from test_capture_win32 import CASES as BOUND_CASES,STEMS as BOUND_STEMS
from test_twain_settings_ui import CASES as SETTINGS_CASES
from test_twain_async import CASES as ASYNC_CASES
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('pi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    tests=('test_scan_edit_pipeline','test_scan_preview_pipeline','test_scan_sharpen','test_scan_sharpen_indexed','test_scan_edit_order','test_twain_settings_ui','test_twain_async','test_capture_win32');names=['driver_reimplementation/native/'+n for n in SOURCES]+[n+ext for n in tests for ext in ('.c','.py')]+['test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','tools/build_capture_win32.py'];files={n:(ROOT/n).read_bytes() for n in names}
    suites=[]
    for label,m,stems in [('ordered',ep,ep.STEMS),('preview',sp,sp.STEMS),('raw',sh,('scan_sharpen',)),('indexed',si,si.STEMS),('records',eo,eo.STEMS)]:
        files[label+'-input.bin'],files[label+'-expected.bin']=m.corpus();suites.append((label,list(stems),m.MESSAGE))
    references=[]
    for prefix,folder,casefile,wirefile in [('new',HERE,'capture-cases.json','original-capture-vectors.bin'),('sat',HERE.parent/'twain-saturation','pipeline-cases.json','original-pipeline-vectors.bin'),('gray',HERE.parent/'twain-edit-order','gray-palette-cases.json','original-gray-palette-vectors.bin')]:
        rows=json.loads((folder/casefile).read_bytes());raw=(folder/wirefile).read_bytes();files[prefix+'-reference.bin']=raw
        for row in rows:
            expected=raw[row['offset']:row['offset']+row['bytes']];assert pin(expected)['sha256']==row['sha256'];references.append((row['case'],row.get('mode','--dump-orientation'),prefix+'-reference.bin',row['offset'],row['bytes'],row['sha256']))
    pins={n:pin(b)['sha256'] for n,b in files.items()}
    for n,b in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    constants=dict(FILES={n:base64.b64encode(zlib.compress(b,9)).decode() for n,b in files.items()},PINS=pins,SUITES=suites,BOUND_STEMS=BOUND_STEMS,BOUND_CASES=BOUND_CASES,SETTINGS_CASES=SETTINGS_CASES,ASYNC_CASES=ASYNC_CASES,REFERENCES=references,RUN_NAME='twain-edit-pipeline-'+work.name)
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
def compile(name,stems,source,opt='-O2',extra=()):
 binary=work/name;run('compile-'+name,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',opt,*extra,'-I'+str(native),*[str(native/(n+'.c')) for n in stems],source,'-o',str(binary)]);binary.chmod(0o500);raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[name]=dict(**pin(raw),data=base64.b64encode(raw).decode());return str(binary)
for label,stems,message in SUITES:
 for opt in ('-O0','-O2'):
  if label=='records' and opt=='-O0':continue
  binary=compile(label+'-'+opt[1:],stems,{'ordered':'test_scan_edit_pipeline.c','preview':'test_scan_preview_pipeline.c','raw':'test_scan_sharpen.c','indexed':'test_scan_sharpen_indexed.c','records':'test_scan_edit_order.c'}[label],opt)
  assert run(label+'-'+opt[1:],[binary])==message;assert run(label+'-'+opt[1:]+'-vectors',[binary,'--vectors'],(work/(label+'-input.bin')).read_bytes())==(work/(label+'-expected.bin')).read_bytes()
base=('twain_core','twain_scan_settings','twain_dib','twain_file');settings=compile('settings',base,'test_twain_settings_ui.c')
for case in SETTINGS_CASES:assert run('settings-'+case,[settings,case])==(case+' settings lifecycle passed; synthetic only\n').encode()
async_binary=compile('async',base+('twain_async_win32',),'test_twain_async.c',extra=('-DSW_TEST_API','-pthread'))
for case in ASYNC_CASES:assert run('async-'+case,[async_binary,case])==(case+' async capture passed; real pthread, synthetic provider\n').encode()
bound=compile('bound',BOUND_STEMS,'test_capture_win32.c',extra=('-DSW_TEST_API',))
for case in BOUND_CASES:run('bound-'+case,[bound,case])
for case,mode,name,offset,n,sha in REFERENCES:
 expected=(work/name).read_bytes()[offset:offset+n];assert pin(expected)['sha256']==sha;assert run('reference-'+case,[bound,case,mode])==expected
assert all(pin((work/n).read_bytes())['sha256']==p for n,p in PINS.items());(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');print(json.dumps(dict(result='PASS-ARMv6-ordered-edit-math-and-bound-integration',directory=str(work),source_pins=PINS,commands=commands,artifacts=artifacts,bound_cases=len(BOUND_CASES),reference_images=len(REFERENCES),settings_cases=len(SETTINGS_CASES),real_pthread_cases=len(ASYNC_CASES),ordered_cases_per_optimization=1944,preview_cases_per_optimization=768,in_place_and_disjoint=True,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False,seconds=time.monotonic()-start)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='User-authorized ordinary uid1000 Pi ARMv6 O0/O2 ordered edits/retained preview/raw/indexed sharpening, full synthetic bound DS regressions and original component references, settings and real pthread snapshots. No sudo, USB, scanner START, services, documents or VM operation.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==12;target=work/'binaries';target.mkdir(mode=0o700)
    for n,p in result['artifacts'].items():raw=base64.b64decode(p.pop('data'),validate=True);assert pin(raw)==p;(target/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes())['sha256']==pins[n] for n in names);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
