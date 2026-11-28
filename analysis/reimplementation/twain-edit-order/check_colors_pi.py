"""Current color controls, actual threads and Mac-identical images on ARMv6."""
from pathlib import Path
import argparse,ast,base64,datetime,hashlib,json,runpy,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_scan_color_edit import corpus as colors,lut_corpus,MESSAGE as COLOR_MESSAGE,STEMS as COLOR_STEMS
from test_scan_edit_order import corpus as records,MESSAGE as RECORD_MESSAGE,STEMS as RECORD_STEMS
def sha(raw):return hashlib.sha256(raw).hexdigest()
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--images',type=Path,required=True);args=parser.parse_args();images=args.images.absolute();image_result=json.loads((images/'result.json').read_bytes());assert image_result['result'].startswith('PASS-')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3);work=HERE/('colors-pi-'+stamp);work.mkdir(mode=0o700)
    from tools.build_capture_win32 import SOURCES
    bound=runpy.run_path(str(ROOT/'test_capture_win32.py'));unit=runpy.run_path(str(ROOT/'test_twain_settings_ui.py'))['CASES'];async_cases=runpy.run_path(str(ROOT/'test_twain_async.py'))['CASES']
    names=['driver_reimplementation/native/'+n for n in SOURCES]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_scan_edit_order.c','test_scan_color_edit.c','test_twain_settings_ui.c','test_twain_async.c'];files={n:(ROOT/n).read_bytes() for n in names}
    for label,make in [('color',colors),('records',records)]:
        data,expected=make();files[label+'-input.bin']=data;files[label+'-expected.bin']=expected
    files['color-luts.bin']=lut_corpus();pins={n:sha(raw) for n,raw in files.items()};expected={}
    for n,item in image_result['source_pins'].items():assert dict(bytes=len((ROOT/n).read_bytes()),sha256=sha((ROOT/n).read_bytes()))==item,n
    for row in image_result['records']:
        raw=(images/(row['case']+'.stdout')).read_bytes();expected[row['case']]=dict(bytes=len(raw),sha256=sha(raw));assert expected[row['case']]==row.get('transfer',row.get('DIB'))
    for n,raw in files.items():
        p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n')
    constants=dict(FILES={n:base64.b64encode(zlib.compress(raw,9)).decode() for n,raw in files.items()},PINS=pins,EXPECTED=expected,STEMS=bound['STEMS'],UNIT=unit,ASYNC=async_cases,COLOR_STEMS=COLOR_STEMS,RECORD_STEMS=RECORD_STEMS,COLOR_MESSAGE=COLOR_MESSAGE,RECORD_MESSAGE=RECORD_MESSAGE,EXTRA=('ui-color-reset-rgb','ui-color-type-rgb'),RUN_NAME='twain-colors-'+stamp)
    program=('\n'.join(k+'='+repr(v) for k,v in constants.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,zlib
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={};images={}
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
for label,stems,source,message in [('color',COLOR_STEMS,'test_scan_color_edit.c',COLOR_MESSAGE),('records',RECORD_STEMS,'test_scan_edit_order.c',RECORD_MESSAGE)]:
 for opt in ('-O0','-O2'):
  name=label+'-'+opt[1:];binary=work/name;run('compile-'+name,base+[opt,*[str(native/(n+'.c')) for n in stems],source,'-o',str(binary)]);binary.chmod(0o500);assert run(name,[str(binary)])==message;assert run(name+'-vectors',[str(binary),'--vectors'],(work/(label+'-input.bin')).read_bytes())==(work/(label+'-expected.bin')).read_bytes()
  if label=='color':assert run(name+'-luts',[str(binary),'--luts'])==(work/'color-luts.bin').read_bytes()
  collect(binary)
binary=work/'settings-O2';run('compile-settings',base+['-O2',*[str(native/(n+'.c')) for n in common],'test_twain_settings_ui.c','-o',str(binary)]);binary.chmod(0o500)
for case in UNIT:assert run('settings-'+case,[str(binary),case])==(case+' settings lifecycle passed; synthetic only\n').encode()
collect(binary);binary=work/'async-O2';run('compile-async',base+['-O2','-DSW_TEST_API','-pthread',*[str(native/(n+'.c')) for n in common+('twain_async_win32',)],'test_twain_async.c','-o',str(binary)]);binary.chmod(0o500)
for case in ASYNC:assert run('async-'+case,[str(binary),case])==(case+' async capture passed; real pthread, synthetic provider\n').encode()
collect(binary);objects=[]
for i,source in enumerate([str(native/(n+'.c')) for n in STEMS]+['test_capture_win32.c']):
 obj=str(work/('bound-'+str(i)+'.o'));run('compile-bound-'+str(i),base+['-O2','-DSW_TEST_API','-c',source,'-o',obj]);objects.append(obj)
binary=work/'bound-O2';run('link-bound',base+objects+['-o',str(binary)]);binary.chmod(0o500)
for case,item in EXPECTED.items():
 raw=run(case,[str(binary),case,'--dump-ui' if case.startswith('ui-') else '--dump-orientation']);assert pin(raw)==item,(case,pin(raw),item);images[case]=base64.b64encode(raw).decode()
for case in EXTRA:assert run(case,[str(binary),case])==(case+' bound capture passed; synthetic API only\n').encode()
collect(binary);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-color-preview-final-transfer-and-record-checkpoint',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,images=images,image_pins=EXPECTED,color_preview_cases=2592,color_LUT_levels=2001,original_record_cases=1001,settings_cases=len(UNIT),async_cases=len(ASYNC),final_transfers=216,preview_images=36,additional_UI_sequences=2,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,stage_complete=False,driver_complete=False)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='Ordinary ARMv6 O0/O2 color/record tests, 2592 acquired preview vectors, all2001 LUT levels and1001 record samples,29 settings flows,39 real-thread flows,216 final transfers and36 previews matching Mac acquired-code reference, two UI sequences. Synthetic provider only; no sudo, USB, services, documents, VM or Windows execution.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==7 and len(result['images'])==252
    for field,folder in [('artifacts','binaries'),('images','images')]:
        target=work/folder;target.mkdir(mode=0o700)
        for name,item in result[field].items():
            raw=base64.b64decode(item.pop('data') if field=='artifacts' else item,validate=True);wanted=item if field=='artifacts' else expected[name];assert dict(bytes=len(raw),sha256=sha(raw))==wanted;(target/name).write_bytes(raw)
        if field=='images':result.pop(field)
    for name in names:assert sha((ROOT/name).read_bytes())==pins[name],name
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts','image_pins')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
