"""One sequential ARMv6 qualification job, synthetic transport only."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from tools.build_capture_win32 import SOURCES
from test_capture_win32 import STEMS
from test_scanner_stream import original_vectors,MESSAGE
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('pi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    names=['driver_reimplementation/native/'+n for n in SOURCES]+['test_scanner_stream.c','test_scanner_acquire.c','test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_capture_size_vectors.h','test_capture_roi_vectors.h']
    files={n:(ROOT/n).read_bytes() for n in names};gold=bytearray();refs=[]
    for args,wanted in original_vectors():refs.append((args,len(gold),len(wanted),pin(wanted)['sha256']));gold.extend(wanted)
    assert len(refs)==36;files['stream-reference.bin']=bytes(gold)
    pins={n:pin(raw)['sha256'] for n,raw in files.items()}
    for n,raw in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    cases=('stream-new-page','stream-coalesced','stream-limit','normal','configured','native-rgb','file-gray','memory-bw','indexed-9-2','progress-cancel-click','ui-preview-gray','ui-preview-rgb','ui-final-gray','ui-final-rgb','ui-list-reset-gray')
    constants=dict(FILES={n:base64.b64encode(zlib.compress(raw,9)).decode() for n,raw in files.items()},PINS=pins,REFERENCES=refs,STREAM_MESSAGE=MESSAGE,STEMS=STEMS,CASES=cases,RUN_NAME='scan-stream-'+work.name)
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
 binary=compile('stream-'+opt[1:],('scanner_acquire',),'test_scanner_stream.c',opt);assert run('stream-'+opt,[binary])==STREAM_MESSAGE
 for args,offset,n,sha in REFERENCES:
  wanted=(work/'stream-reference.bin').read_bytes()[offset:offset+n];assert pin(wanted)['sha256']==sha
  assert run('reference-'+opt+'-'+'-'.join(map(str,args)),[binary,'--vectors',*map(str,args)])==wanted
binary=compile('legacy-acquire',('scanner_acquire',),'test_scanner_acquire.c','-O2');assert run('legacy-acquire',[binary])==b'12 native acquisition groups passed; synthetic frames only\n'
binary=compile('bound',STEMS,'test_capture_win32.c','-O2',('-DSW_TEST_API',))
for case in CASES:assert run('bound-'+case,[binary,case])==(case+' bound capture passed; synthetic API only\n').encode()
assert all(pin((work/n).read_bytes())['sha256']==v for n,v in PINS.items())
print(json.dumps(dict(result='PASS-ARMv6-raw-stream-receiver-and-bound-frame-boundaries',directory=str(work),source_pins=PINS,commands=commands,artifacts=artifacts,stream_flows_per_optimization=216,failure_counter_empty_groups_per_optimization=15,original_reference_rows_per_optimization=36,legacy_acquire_groups=12,bound_cases=list(CASES),root_invocations=0,USB_opened=False,scanner_START=False,services_modified=False,documents_accessed=False,VM_mutations=False,Windows_execution=False,TWAIN_live_multi_image_publication_connected=False,driver_complete=False,seconds=time.monotonic()-started)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='Authorized uid1000 ARMv6 raw complete-page/sheet/NewPage stream O0/O2, original36 event/page comparisons, callback cancellation/failure/limits/empty/counter ownership, legacy12 groups, actual bound adapter15 synthetic cases including three new frame boundaries. One sequential build job; no root, USB, scanner START, services, documents or VM.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==4 and len(result['commands'])==94
    folder=work/'binaries';folder.mkdir(mode=0o700)
    for n,v in result['artifacts'].items():raw=base64.b64decode(v.pop('data'),validate=True);assert pin(raw)==v;(folder/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes())['sha256']==pins[n] for n in names)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(work);return 0
if __name__=='__main__':raise SystemExit(main())
