"""Ordinary uid1000 ARMv6 Size-focus core, corrected display and prior bound UI regressions."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from tools.build_capture_win32 import SOURCES
import test_twain_dimensions as dimensions
import test_twain_size_edit as size_edit
import test_twain_size_ui as size_ui
import test_twain_number as number
from test_capture_win32 import STEMS as BOUND_STEMS,DIMENSION_UI_CASES,SIZE_UI_CASES,UI_CASES as ALL_UI_CASES,fitted_ui_references
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('pi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    tests=('test_twain_size_ui','test_twain_size_edit','test_twain_number','test_twain_dimensions','test_capture_win32');names=['driver_reimplementation/native/'+n for n in SOURCES]+[n+ext for n in tests for ext in ('.c','.py')]+['test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_capture_size_vectors.h','test_twain_number_fixture.h'];names += ['driver_reimplementation/native/twain_size_edit.c','driver_reimplementation/native/twain_size_edit.h'];files={n:(ROOT/n).read_bytes() for n in names}
    files['edit-input.bin'],files['edit-expected.bin']=size_edit.corpus()
    files['number-input.bin'],files['number-expected.bin']=number.corpus()
    for kind in ('edit','tracker','ratio'):files['new-'+kind+'-input.bin'],files['new-'+kind+'-expected.bin']=size_ui.corpus(kind)
    for label in ('dimension','format'):files[label+'-input.bin'],files[label+'-expected.bin']=dimensions.corpus(label)
    rows,_=fitted_ui_references();files['previous-UI-reference.bin']=(HERE.parent/'twain-preview-sharpen/original-UI-vectors.bin').read_bytes()
    references=[(r['case'],'--dump-ui-layout','previous-UI-reference.bin',r['offset'],r['bytes'],r['sha256']) for r in rows]
    new_rows=json.loads((HERE.parent/'twain-size-edit/UI-cases.json').read_bytes());files['dimension-UI-reference.bin']=(HERE.parent/'twain-size-edit/original-UI-vectors.bin').read_bytes()
    references += [(r['case'],'--dump-dimensions','dimension-UI-reference.bin',r['offset'],r['bytes'],r['sha256']) for r in new_rows]
    size_rows=json.loads((HERE/'UI-cases.json').read_bytes());files['size-UI-reference.bin']=(HERE/'original-UI-vectors.bin').read_bytes();references += [(r['case'],'--dump-size','size-UI-reference.bin',r['offset'],r['bytes'],r['sha256']) for r in size_rows]
    referenced={r[0] for r in references};ui_cases=tuple(n for n in ALL_UI_CASES if n not in referenced);assert len(ui_cases)==139 and len(references)==760
    pins={n:pin(b)['sha256'] for n,b in files.items()}
    for n,b in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    suites=[('size-ui',('twain_size_edit','twain_selection'),'test_twain_size_ui.c',size_ui.MESSAGE,[('new-edit','--edits'),('new-tracker','--trackers'),('new-ratio','--ratios')]),('number',('twain_number',),'test_twain_number.c',number.MESSAGE,[('number','--vectors')]),('size-edit',('twain_size_edit',),'test_twain_size_edit.c',size_edit.MESSAGE,[('edit','--vectors')]),('dimensions',('twain_dimensions',),'test_twain_dimensions.c',dimensions.MESSAGE,[('dimension','--vectors'),('format','--format')])]
    constants=dict(FILES={n:base64.b64encode(zlib.compress(b,9)).decode() for n,b in files.items()},PINS=pins,SUITES=suites,BOUND_STEMS=BOUND_STEMS,UI_CASES=ui_cases,REFERENCES=references,RUN_NAME='twain-size-ui-'+work.name)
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
 r=subprocess.run(argv,input=data,capture_output=True,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=900);record=dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr));commands.append(record)
 with (work/'commands.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
 assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr[:2000]);return r.stdout
native=work/'driver_reimplementation/native'
def compile(name,stems,source,opt,extra=()):
 binary=work/name;run('compile-'+name,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',opt,*extra,'-I'+str(native),*[str(native/(n+'.c')) for n in stems],source,'-o',str(binary)]);binary.chmod(0o500);raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[name]=dict(**pin(raw),data=base64.b64encode(raw).decode());return str(binary)
for opt in ('-O0','-O2'):
 for label,stems,source,message,vectors in SUITES:
  name=label+'-'+opt[1:];binary=compile(name,stems,source,opt);assert run(name,[binary])==message
  for data_name,mode in vectors:assert run(name+'-'+data_name,[binary,mode],(work/(data_name+'-input.bin')).read_bytes())==(work/(data_name+'-expected.bin')).read_bytes()
bound=compile('bound',BOUND_STEMS,'test_capture_win32.c','-O2',('-DSW_TEST_API',))
for case in UI_CASES:run('UI-'+case,[bound,case])
for case,mode,name,offset,n,sha in REFERENCES:
 expected=(work/name).read_bytes()[offset:offset+n];assert pin(expected)['sha256']==sha;assert run('reference-'+case,[bound,case,mode])==expected
assert all(pin((work/n).read_bytes())['sha256']==p for n,p in PINS.items());(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');print(json.dumps(dict(result='PASS-ARMv6-connected-Size-window-and-core-regressions',directory=str(work),source_pins=PINS,commands=commands,artifacts=artifacts,dimension_cases_per_optimization=14848,edit_cases_per_optimization=13408,format_cases_per_optimization=6013,UI_cases=899,Size_UI_reference_cases=512,Size_UI_special_cases=15,focus_commit_cases_per_optimization=22624,tracker_cases_per_optimization=2300,ratio_cases_per_optimization=336,number_cases_per_optimization=9202,UI_readout_snapshots=19712,UI_reference_images=240,reference_cases=len(REFERENCES),root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False,seconds=time.monotonic()-start)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='User-authorized uid1000 ARMv6 O0/O2 actual numeric tracker/no-preview focus/ratio and UTF16 parsing, connected54-control Size fields, prior dimension arithmetic and legacy decimal formatting, 19712 readout snapshots, current UI lifecycle and prior DIB/draw references. Synthetic only; no sudo, USB/scanner START, services, documents or VM actions.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==9;target=work/'binaries';target.mkdir(mode=0o700)
    for n,p in result['artifacts'].items():raw=base64.b64decode(p.pop('data'),validate=True);assert pin(raw)==p;(target/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes())['sha256']==pins[n] for n in names);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
