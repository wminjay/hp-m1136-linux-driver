"""One sequential ARMv6 bound multi-image Preview and live capture qualification job; memory Win32 APIs only."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_twain_live import CASES as GENERIC_CASES,LIFECYCLES
from test_twain_multi_preview import CASES as MULTI_CASES
from test_twain_stream_win32 import CASES as NATIVE_CASES
from test_capture_win32 import STEMS as BOUND_STEMS,CASES as ALL_BOUND_CASES
from tools.build_capture_win32 import SOURCES
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('pi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    native=ROOT/'driver_reimplementation/native'
    stems=('twain_core','twain_scan_settings','twain_dib','twain_file','twain_publication','scanner_acquire')
    names=['driver_reimplementation/native/'+n for n in SOURCES]+['test_scan_live_provider.c','test_twain_multi_preview.c','test_twain_stream_win32.c','test_twain_async.c','test_twain_live.c','test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_capture_size_vectors.h','test_capture_roi_vectors.h','analysis/reimplementation/scan-live-provider/legacy-provider-references.bin']
    files={n:(ROOT/n).read_bytes() for n in names}
    reference=json.loads((HERE.parent/'scan-live-provider/legacy-provider-references.json').read_bytes())
    bound_cases=('normal','configured','native-rgb','file-gray','memory-bw','indexed-9-2','stream-new-page','stream-coalesced','stream-two-pages','orient-0-1-0-0','orient-alloc','orient-free','progress-cancel-click','ui-preview-gray','ui-preview-rgb','ui-final-gray','ui-final-rgb','ui-list-reset-gray','ui-pipe-0-rgb','ui-size-special-tiny-negative-final-gray','ui-orientation-preview-again','ui-orientation-memory-fail','ui-orientation-viewport-fail','ui-crop-wide-7-gray','ui-crop-tall-7-rgb')
    assert len(bound_cases)==25 and all(n in ALL_BOUND_CASES for n in bound_cases)
    pins={n:pin(raw)['sha256'] for n,raw in files.items()}
    for n,raw in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    constants=dict(FILES={n:base64.b64encode(zlib.compress(raw,9)).decode() for n,raw in files.items()},PINS=pins,STEMS=stems,BOUND_STEMS=BOUND_STEMS,NATIVE_STEMS=('twain_core','twain_scan_settings','twain_dib','twain_file','twain_async_win32','twain_stream_win32','twain_publication'),REFERENCES=reference['rows'],NATIVE_CASES=NATIVE_CASES,GENERIC_CASES=('matrix','channel',*GENERIC_CASES,*LIFECYCLES),BOUND_CASES=bound_cases,MULTI_CASES=MULTI_CASES,RUN_NAME='multi-preview-'+work.name)
    program=('\n'.join(k+'='+repr(v) for k,v in constants.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,time,zlib
started=time.monotonic();assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');s=parent.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==1000 and not s.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);commands=[];artifacts={}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
for n,encoded in FILES.items():
 raw=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(raw)['sha256']==PINS[n];p=work/n;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400)
def run(label,args,data=None):
 r=subprocess.run(args,input=data,capture_output=True,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=1800);row=dict(label=label,argv=args,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr));commands.append(row)
 with (work/'commands.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
 assert r.returncode==0 and not r.stderr,(label,r.returncode,r.stderr[:4000]);return r.stdout
native=work/'driver_reimplementation/native'
def compile(label,stems,source,opt,extra=()):
 binary=work/label;run('compile-'+label,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',opt,*extra,'-I'+str(native),*[str(native/(s+'.c')) for s in stems],source,'-o',str(binary)]);binary.chmod(0o500);raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[label]=dict(**pin(raw),data=base64.b64encode(raw).decode());return str(binary)
for opt in ('-O0','-O2'):
 binary=compile('native-'+opt[1:],NATIVE_STEMS,'test_twain_stream_win32.c',opt,('-DSW_TEST_API','-pthread'))
 for case in NATIVE_CASES:
  expected=b'24 native bound stream ownership flows passed\n' if case=='matrix' else (case+' native bound stream ownership passed\n').encode()
  assert run('native-'+opt+'-'+case,[binary,case])==expected
for opt in ('-O0','-O2'):
 binary=compile('provider-'+opt[1:],BOUND_STEMS,'test_twain_multi_preview.c',opt,('-DSW_TEST_API','-pthread'))
 gold=(work/'analysis/reimplementation/scan-live-provider/legacy-provider-references.bin').read_bytes()
 for row in REFERENCES:
  wanted=gold[row['offset']:row['offset']+row['bytes']];assert pin(wanted)['sha256']==row['sha256']
  for mode in ('legacy','stream'):assert run(mode+'-'+opt+'-'+'-'.join(map(str,row['parameters'])),[binary,'provider',mode,*map(str,row['parameters'])])==wanted
 for pixel in range(4):
  for method in (0,2):
   row=next(r for r in REFERENCES if r['parameters']==[pixel,method,1]);wanted=gold[row['offset']:row['offset']+row['bytes']]
   assert run('threaded-'+opt+'-'+str(pixel)+'-'+str(method),[binary,'provider','threaded',str(pixel),str(method),'1'])==wanted
 for case in ('empty',*('failure-'+str(i) for i in range(1,8))):assert run('provider-'+opt+'-'+case,[binary,'provider',case,'1','2','0'])==b''
 for arguments in MULTI_CASES:
  expected=b'PASS quarantined multi-preview ownership; synthetic only\n' if arguments[0]=='free-fail' else b'PASS bound multi-preview navigation, per-page pixels/edits/ROI and ownership; synthetic only\n'
  assert run('multi-'+opt+'-'+'-'.join(arguments),[binary,*arguments])==expected
 if opt=='-O2':
  for case in BOUND_CASES:assert run('bound-'+case,[binary,'bound',case])==(case+' bound capture passed; synthetic API only\n').encode()
binary=compile('generic',STEMS,'test_twain_live.c','-O2',('-pthread',))
for case in GENERIC_CASES:
 out=run('generic-'+case,[binary,case]);assert out.endswith(b'\n') and b'passed' in out
assert all(pin((work/n).read_bytes())['sha256']==v for n,v in PINS.items())
print(json.dumps(dict(result='PASS-ARMv6-multi-preview-and-live-capture',directory=str(work),source_pins=PINS,commands=commands,artifacts=artifacts,native_cases=list(NATIVE_CASES),native_normal_flows_per_optimization=24,provider_reference_rows_per_optimization=48,provider_reference_comparisons_per_optimization=96,provider_threaded_cases_per_optimization=8,provider_failure_empty_cases_per_optimization=8,generic_cases=list(GENERIC_CASES),bound_cases=list(BOUND_CASES),multi_cases=list(MULTI_CASES),root_invocations=0,USB_opened=False,scanner_START=False,services_modified=False,documents_accessed=False,VM_mutations=False,Windows_execution=False,bound_frontend_stream_registered=True,driver_complete=False,seconds=time.monotonic()-started)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='Authorized uid1000 sequential ARMv6 synthetic Win32/USB: current production raw stream provider and transform pipeline, baseline48 reference comparisons, real pthread bound async/channel/lease/module owner including64MiB budget and unknown API retirement, active ColorRes caches, generic stream ownership and20 actual bound frontend regressions. One compiler job; no root, physical USB/scanner START, services, documents or VM.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==5 and len(result['commands'])==397
    folder=work/'binaries';folder.mkdir(mode=0o700)
    for n,v in result['artifacts'].items():raw=base64.b64decode(v.pop('data'),validate=True);assert pin(raw)==v;(folder/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes())['sha256']==pins[n] for n in names)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(work);return 0
if __name__=='__main__':raise SystemExit(main())
