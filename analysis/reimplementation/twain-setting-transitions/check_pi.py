"""One owned ordinary-user ARMv6 production-O2/fixture-O0 qualification; synthetic APIs, no USB."""
from pathlib import Path
import base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from tools.build_capture_win32 import SOURCES
from test_capture_win32 import STEMS,CASES as BOUND_ALL
from test_twain_preview_transfer import CASES
from test_twain_preview_core import CASES as CORE_CASES
from test_twain_multi_preview import CASES as MULTI_CASES
from test_twain_setting_transitions import CASES as TRANSITION_CASES

def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('pi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    names=['driver_reimplementation/native/'+n for n in SOURCES]
    names+=['test_twain_setting_transitions.c','test_twain_setting_transitions.py','analysis/reimplementation/twain-setting-transitions/original-transitions.json','analysis/reimplementation/twain-setting-transitions/original-shared-preview.json','analysis/reimplementation/twain-setting-transitions/original-retained-conversion.json','test_twain_preview_transfer.c','test_twain_preview_transfer.py','test_twain_preview_core.c','test_twain_preview_core.py','test_twain_multi_preview.c','test_scan_live_provider.c','test_capture_win32.c','test_capture_win32.py','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_capture_size_vectors.h','test_capture_roi_vectors.h','analysis/reimplementation/scan-live-provider/legacy-provider-references.bin','analysis/reimplementation/scan-live-provider/legacy-provider-references.json']
    files={n:(ROOT/n).read_bytes() for n in names};pins={n:pin(b)['sha256'] for n,b in files.items()}
    for n,b in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    bound=('normal','configured','native-rgb','file-gray','memory-bw','indexed-9-2','stream-new-page','stream-coalesced','stream-two-pages','orient-0-1-0-0','orient-alloc','orient-free','progress-cancel-click','ui-preview-gray','ui-preview-rgb','ui-final-gray','ui-final-rgb','ui-list-reset-gray','ui-pipe-0-rgb','ui-size-special-tiny-negative-final-gray','ui-orientation-preview-again','ui-orientation-memory-fail','ui-orientation-viewport-fail','ui-crop-wide-7-gray','ui-crop-tall-7-rgb')
    assert len(bound)==25 and all(x in BOUND_ALL for x in bound)
    constants=dict(FILES={n:base64.b64encode(zlib.compress(b,9)).decode() for n,b in files.items()},PINS=pins,STEMS=STEMS,TRANSFER_CASES=CASES,TRANSITION_CASES=TRANSITION_CASES,CORE_CASES=CORE_CASES,MULTI_CASES=MULTI_CASES,BOUND_CASES=bound,RUN_NAME='setting-transitions-'+work.name)
    program=('\n'.join(k+'='+repr(v) for k,v in constants.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,importlib.util,json,os,stat,struct,subprocess,sys,time,zlib
started=time.monotonic();assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');st=parent.lstat();assert stat.S_ISDIR(st.st_mode) and st.st_uid==1000 and not st.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);commands=[];artifacts={}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
for name,encoded in FILES.items():
 raw=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(raw)['sha256']==PINS[name];p=work/name;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400)
def run(label,args,data=None):
 r=subprocess.run(args,input=data,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},capture_output=True,timeout=1200)
 row=dict(label=label,argv=args,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr));commands.append(row)
 with (work/'commands.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
 assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr[:4000]);return r.stdout
native=work/'driver_reimplementation/native';objects={};object_pins={}
def compile(label,stems,source,extra=()):
 binary=work/label
 for stem in stems:
  if stem not in objects:
   obj=work/('native-'+stem+'.o')
   run('compile-native-'+stem,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-O2',*extra,'-I'+str(native),'-c',str(native/(stem+'.c')),'-o',str(obj)])
   obj.chmod(0o400);objects[stem]=str(obj);object_pins[stem]=pin(obj.read_bytes())
 harness=work/(label+'-fixture.o')
 run('compile-fixture-'+label,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-O0',*extra,'-I'+str(native),'-c',source,'-o',str(harness)])
 harness.chmod(0o400)
 run('link-'+label,['/usr/bin/gcc',*extra,*[objects[n] for n in stems],str(harness),'-o',str(binary)])
 binary.chmod(0o500);raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[label]=dict(**pin(raw),data=base64.b64encode(raw).decode());return str(binary)

sys.path.insert(0,str(work));spec=importlib.util.spec_from_file_location('transfer_reference',work/'test_twain_preview_transfer.py');reference=importlib.util.module_from_spec(spec);spec.loader.exec_module(reference);gold=reference.references()
run('syntax-ui',['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-DSW_TEST_API','-I'+str(native),'-fsyntax-only',str(native/'twain_settings_win32.c')])
binary=compile('setting-transitions',STEMS,'test_twain_setting_transitions.c',('-DSW_TEST_API','-pthread'))
spec=importlib.util.spec_from_file_location('settings_reference',work/'test_twain_setting_transitions.py');settings=importlib.util.module_from_spec(spec);spec.loader.exec_module(settings)
data,wanted=settings.policy_corpus();assert run('original-policy',[binary,'--policy'],data)==wanted
shared_gold=settings.shared_references(gold);converted=settings.converted_references(shared_gold,False);inverted=settings.converted_references(shared_gold,True)
for case in TRANSITION_CASES:
 raw=run('setting-'+'-'.join(case),[binary,*case])
 if case[0] in ('accept','accept-edited') and case[3:5]==('1','1') and case[6]=='1':reference.check_pixels(raw,int(case[1]),int(case[2]),'edited' if case[0]=='accept-edited' else 'normal',shared_gold)
 elif case[0] in ('change-accept','change-inverted'):
  wanted=inverted if case[0]=='change-inverted' else converted if int(case[1])>=2 and int(case[2])<=1 else shared_gold
  reference.check_pixels(raw,int(case[2]),int(case[3]),'normal',wanted)
 else:assert not raw
for case in TRANSFER_CASES:
 raw=run('transfer-'+'-'.join(case),[binary,'bridge',*case])
 if case[0] in ('normal','edited','alloc','crop'):reference.check_pixels(raw,int(case[1]),int(case[2]),case[0],gold)
for case in MULTI_CASES:
 wanted=b'PASS quarantined multi-preview ownership; synthetic only\n' if case[0]=='free-fail' else b'PASS bound multi-preview navigation, per-page pixels/edits/ROI and ownership; synthetic only\n'
 assert run('multi-'+'-'.join(case),[binary,'bridge','multi',*case])==wanted
refs=json.loads((work/'analysis/reimplementation/scan-live-provider/legacy-provider-references.json').read_bytes())['rows'];raw=(work/'analysis/reimplementation/scan-live-provider/legacy-provider-references.bin').read_bytes()
for row in refs:
 wanted=raw[row['offset']:row['offset']+row['bytes']];assert pin(wanted)['sha256']==row['sha256']
 for mode in ('legacy','stream'):assert run(mode+'-'+'-'.join(map(str,row['parameters'])),[binary,'bridge','multi','provider',mode,*map(str,row['parameters'])])==wanted
for pixel in range(4):
 for method in (0,2):
  row=next(r for r in refs if r['parameters']==[pixel,method,1]);wanted=raw[row['offset']:row['offset']+row['bytes']]
  assert run('threaded-'+str(pixel)+'-'+str(method),[binary,'bridge','multi','provider','threaded',str(pixel),str(method),'1'])==wanted
for case in ('empty',*('failure-'+str(i) for i in range(1,8))):assert run('provider-'+case,[binary,'bridge','multi','provider',case,'1','2','0'])==b''
for case in BOUND_CASES:assert run('bound-'+case,[binary,'bridge','multi','bound',case])==(case+' bound capture passed; synthetic API only\n').encode()
binary=compile('preview-core',('twain_core','twain_scan_settings','twain_dib','twain_file','twain_publication'),'test_twain_preview_core.c')
for case in CORE_CASES:assert run('core-'+case,[binary,case])==b''
assert all(pin((work/n).read_bytes())['sha256']==v for n,v in PINS.items())
result=dict(result='PASS-ARMv6-settings-transitions-and-retained-Accept-progress',remote_directory=str(work),uid=os.getuid(),machine=os.uname().machine,seconds=time.monotonic()-started,source_pins=PINS,commands=commands,artifacts=artifacts,transition_cases=len(TRANSITION_CASES),original_policy_cases=1692,transfer_cases=len(TRANSFER_CASES),core_cases=len(CORE_CASES),multi_cases=len(MULTI_CASES),provider_reference_comparisons=96,provider_threads=8,provider_failures=8,bound_cases=len(BOUND_CASES),optimization='production-O2-fixture-O0',native_objects=object_pins,USB_opened=False,scanner_START=False,Windows_execution=False,driver_complete=False)
(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
'''
    rc=exchange(work,program,scope='ordinary uid1000 ARMv6 O2 compile and synthetic retained-preview/pending/image transfers only; no root, USB, service, user documents or VM')
    assert not rc and not (work/'ssh.stderr').read_bytes()
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins
    folder=work/'binaries';folder.mkdir(mode=0o700)
    for n,v in result['artifacts'].items():b=base64.b64decode(v.pop('data'),validate=True);assert pin(b)==v;(folder/n).write_bytes(b)
    assert all(pin((ROOT/n).read_bytes())['sha256']==v for n,v in pins.items())
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(work)
if __name__=='__main__':main()
