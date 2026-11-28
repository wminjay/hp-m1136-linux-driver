"""Run current saturation/ordered color, full synthetic bound and real-thread tests on Pi."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,runpy,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_scan_saturation import corpus as saturation,MESSAGE as SAT_MESSAGE
from test_scan_edit_color import corpus as ordered,MESSAGE as ORDER_MESSAGE,STEMS as ORDER_STEMS
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    from tools.build_capture_win32 import SOURCES
    bound=runpy.run_path(str(ROOT/'test_capture_win32.py'));unit=runpy.run_path(str(ROOT/'test_twain_settings_ui.py'))['CASES'];async_cases=runpy.run_path(str(ROOT/'test_twain_async.py'))['CASES']
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3);work=HERE/('pi-'+stamp);work.mkdir(mode=0o700)
    names=['driver_reimplementation/native/'+n for n in SOURCES]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_scan_saturation.c','test_scan_edit_color.c','test_twain_settings_ui.c','test_twain_async.c']
    files={n:(ROOT/n).read_bytes() for n in names}
    for label,make in [('saturation',saturation),('ordered',ordered)]:files[label+'-input.bin'],files[label+'-expected.bin']=make()
    expected={}
    for folder,casefile,wirefile in [(HERE,'pipeline-cases.json','original-pipeline-vectors.bin'),(HERE.parent/'twain-edit-order','gray-palette-cases.json','original-gray-palette-vectors.bin')]:
        gold=(folder/wirefile).read_bytes()
        for row in json.loads((folder/casefile).read_bytes()):
            raw=gold[row['offset']:row['offset']+row['bytes']];assert pin(raw)['sha256']==row['sha256'];expected[row['case']]=pin(raw)
    pins={n:pin(raw)['sha256'] for n,raw in files.items()};(work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n')
    for n,raw in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    constants=dict(FILES={n:base64.b64encode(zlib.compress(raw,9)).decode() for n,raw in files.items()},PINS=pins,EXPECTED=expected,STEMS=bound['STEMS'],CASES=bound['CASES'],UNIT=unit,ASYNC=async_cases,ORDER_STEMS=ORDER_STEMS,SAT_MESSAGE=SAT_MESSAGE,ORDER_MESSAGE=ORDER_MESSAGE,RUN_NAME='twain-saturation-'+stamp)
    program=('\n'.join(k+'='+repr(v) for k,v in constants.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,zlib
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={};image_pins={}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
for name,encoded in FILES.items():
 raw=zlib.decompress(base64.b64decode(encoded,validate=True));assert hashlib.sha256(raw).hexdigest()==PINS[name];p=work/name;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400);pins[name]=hashlib.sha256(raw).hexdigest()
def run(label,argv,data=None):
 r=subprocess.run(argv,cwd=work,input=data,capture_output=True,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=240);commands.append(dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr)));(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr[:3000]);return r.stdout
def collect(binary):
 raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[binary.name]=dict(**pin(raw),data=base64.b64encode(raw).decode())
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-I'+str(native)];common=('twain_core','twain_scan_settings','twain_dib','twain_file')
for label,stems,source,message in [('saturation',('scan_saturation',),'test_scan_saturation.c',SAT_MESSAGE),('ordered',ORDER_STEMS,'test_scan_edit_color.c',ORDER_MESSAGE)]:
 for opt in ('-O0','-O2'):
  name=label+'-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt,*[str(native/(n+'.c')) for n in stems],source,'-o',str(binary)]);binary.chmod(0o500);assert run(name,[str(binary)])==message;assert run(name+'-vectors',[str(binary),'--vectors'],(work/(label+'-input.bin')).read_bytes())==(work/(label+'-expected.bin')).read_bytes();collect(binary)
binary=work/'settings-O2';run('compile-settings',base+['-O2',*[str(native/(n+'.c')) for n in common],'test_twain_settings_ui.c','-o',str(binary)]);binary.chmod(0o500)
for case in UNIT:assert run('settings-'+case,[str(binary),case])==(case+' settings lifecycle passed; synthetic only\n').encode()
collect(binary);binary=work/'async-O2';run('compile-async',base+['-O2','-DSW_TEST_API','-pthread',*[str(native/(n+'.c')) for n in common+('twain_async_win32',)],'test_twain_async.c','-o',str(binary)]);binary.chmod(0o500)
for case in ASYNC:assert run('async-'+case,[str(binary),case])==(case+' async capture passed; real pthread, synthetic provider\n').encode()
collect(binary);objects=[]
for i,source in enumerate([str(native/(n+'.c')) for n in STEMS]+['test_capture_win32.c']):
 obj=str(work/('bound-'+str(i)+'.o'));run('compile-bound-'+str(i),base+['-O2','-DSW_TEST_API','-c',source,'-o',obj]);objects.append(obj)
binary=work/'bound-O2';run('link-bound',base+objects+['-o',str(binary)]);binary.chmod(0o500)
for case in CASES:assert run(case,[str(binary),case])==(case+' bound capture passed; synthetic API only\n').encode()
for case,item in EXPECTED.items():
 raw=run('image-'+case,[str(binary),case,'--dump-ui' if case.startswith('ui-') else '--dump-orientation']);assert pin(raw)==item,(case,pin(raw),item);image_pins[case]=pin(raw)
collect(binary);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-saturation-ordered-color-and-full-bound-regression',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,image_pins=image_pins,saturation_cases_per_optimization=4020,ordered_cases_per_optimization=630,settings_cases=len(UNIT),async_cases=len(ASYNC),bound_cases=len(CASES),exact_images=len(EXPECTED),root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='Ordinary uid1000 ARMv6 saturation and ordered-color O0/O2 vectors, current full bound synthetic regression, settings lifecycle and real pthread checks, 104 saturation and 72 Gray complete image comparisons. No sudo, USB, services, documents, VM or Windows execution.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==7 and result['exact_images']==176 and result['bound_cases']==1354
    target=work/'binaries';target.mkdir(mode=0o700)
    for name,item in result['artifacts'].items():raw=base64.b64decode(item.pop('data'),validate=True);assert pin(raw)==item;(target/name).write_bytes(raw)
    for name in names:assert pin((ROOT/name).read_bytes())['sha256']==pins[name],name
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts','image_pins')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
