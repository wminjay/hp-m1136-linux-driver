"""ARMv6 crop pixels, original preview corpus, and current bound window paths."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from tools.build_capture_win32 import SOURCES
import test_scan_crop as crop
import test_scan_preview as preview
import test_twain_selected as selected
import test_scan_image_list as images
from test_twain_pending import CASES as PENDING_CASES
from test_capture_win32 import STEMS,UI_CASES,CROP_HIDDEN_CASES,fitted_ui_references
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('pi-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    names=['driver_reimplementation/native/'+n for n in SOURCES]+['test_twain_pending.c','test_capture_win32.c','test_capture_win32.py','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_capture_size_vectors.h','test_capture_roi_vectors.h','test_scan_crop.c','test_scan_crop.py','test_scan_preview.c','test_scan_preview.py','test_twain_selected.c','test_twain_selected.py','test_scan_image_list.c','test_scan_image_list.py']
    files={n:(ROOT/n).read_bytes() for n in names}
    reference=json.loads((HERE/'original-reference.json').read_bytes());pending_rows=[]
    for row in reference['GET']:
        if row['state'] in (4,5,6,7) and row['thread']==0:
            pending_rows.append(((1,row['state'],row['count'],row['preview_done_flag'],0),(row['return_code'],row['condition'],int.from_bytes(bytes.fromhex(row['pending_bytes'])[:2],'little'),row['state'],0xa5a5a5a5,0)))
    for row in reference['rows']:
        if row['state'] in (6,7) and not row['cancel'] and not row['receiving'] and not row['live'] and (row['op']=='ENDXFER' or not row['active']):
            pending_rows.append(((0x701 if row['op']=='ENDXFER' else 7,row['state'],row['queued'],1,row['active']),(row['return_code'],row['condition'],row['output_count'],row['next_state'],0xa5a5a5a5,len(row['released']))))
    assert len(pending_rows)==42
    files['pending-input.txt']=''.join(' '.join(map(str,args))+'\n' for args,_ in pending_rows).encode()
    files['pending-expected.txt']=''.join(' '.join(map(str,expected))+'\n' for _,expected in pending_rows).encode()
    for kind in ('pixel','mils','receiver'):files[kind+'-input.bin'],files[kind+'-expected.bin']=crop.corpus(kind)
    files['selected-input.bin'],files['selected-expected.bin']=selected.corpus()
    files['list-input.bin'],files['list-expected.bin']=images.corpus()
    files['zoom-input.bin'],files['zoom-expected.bin']=preview.zoom_corpus();files['preview-corpus.bin']=(HERE.parent/'scan-shrink-preview/original-corpus.bin').read_bytes()
    refs=[];rows,_=fitted_ui_references();files['preview-reference.bin']=(HERE.parent/'twain-preview-sharpen/original-UI-vectors.bin').read_bytes();refs += [(r['case'],'--dump-ui-layout','preview-reference.bin',r['offset'],r['bytes'],r['sha256']) for r in rows]
    for stage,mode,label in (('twain-size-edit','--dump-dimensions','dimensions'),('twain-size-ui','--dump-size','size'),('scan-crop','--dump-ui-layout','crop')):
        folder=HERE.parent/stage;rows=json.loads((folder/'UI-cases.json').read_bytes());files[label+'-reference.bin']=(folder/'original-UI-vectors.bin').read_bytes();refs += [(r['case'],mode,label+'-reference.bin',r['offset'],r['bytes'],r['sha256']) for r in rows]
    referenced={r[0] for r in refs};cases=tuple(c for c in UI_CASES if c not in referenced);assert len(refs)==824 and len(cases)==150 and len(UI_CASES)==974 and len(CROP_HIDDEN_CASES)==8
    pins={n:pin(raw)['sha256'] for n,raw in files.items()}
    for n,raw in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    constants=dict(PENDING_CASES=PENDING_CASES,FILES={n:base64.b64encode(zlib.compress(raw,9)).decode() for n,raw in files.items()},PINS=pins,STEMS=STEMS,PREVIEW_STEMS=tuple(Path(n).stem for n in preview.SOURCES),LIST_MESSAGE=images.MESSAGE,SELECTED_STEMS=selected.STEMS,SELECTED_MESSAGE=selected.MESSAGE,CROP_MESSAGE=crop.MESSAGE,PREVIEW_MESSAGE=b'18 preview fit, shrink, preparation and ownership groups passed; synthetic only\n',CASES=cases,HIDDEN_CASES=CROP_HIDDEN_CASES,REFERENCES=refs,RUN_NAME='pending-transfers-'+work.name)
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
 assert r.returncode==0 and not r.stderr,(label,r.returncode,r.stderr[:4000]);return r.stdout
native=work/'driver_reimplementation/native'
def compile(name,stems,source,opt,extra=()):
 p=work/name;run('compile-'+name,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',opt,*extra,'-I'+str(native),*[str(native/(s+'.c')) for s in stems],source,'-o',str(p)]);p.chmod(0o500);raw=p.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[name]=dict(**pin(raw),data=base64.b64encode(raw).decode());return str(p)
for opt in ('-O0','-O2'):
 binary=compile('pending-'+opt[1:],('twain_core','twain_scan_settings','twain_dib','twain_file'),'test_twain_pending.c',opt,('-pthread',))
 for case in PENDING_CASES:assert run('pending-'+opt+'-'+case,[binary,case])==(case+' pending transfer ownership passed; synthetic pages only\n').encode()
 assert run('pending-reference-'+opt,[binary,'reference'],(work/'pending-input.txt').read_bytes())==(work/'pending-expected.txt').read_bytes()
 binary=compile('list-'+opt[1:],('scan_image_list',),'test_scan_image_list.c',opt);assert run('list-'+opt,[binary])==LIST_MESSAGE
 assert run('list-vectors-'+opt,[binary,'--vectors'],(work/'list-input.bin').read_bytes())==(work/'list-expected.bin').read_bytes()
 binary=compile('selected-'+opt[1:],SELECTED_STEMS,'test_twain_selected.c',opt);assert run('selected-'+opt,[binary])==SELECTED_MESSAGE
 assert run('selected-layout-'+opt,[binary,'--layout'],(work/'selected-input.bin').read_bytes())==(work/'selected-expected.bin').read_bytes()
 binary=compile('crop-'+opt[1:],('scan_crop',),'test_scan_crop.c',opt);assert run('crop-'+opt,[binary])==CROP_MESSAGE
 for kind in ('pixel','mils','receiver'):assert run('crop-'+opt+'-'+kind,[binary,'--receiver' if kind=='receiver' else '--vectors'],(work/(kind+'-input.bin')).read_bytes())==(work/(kind+'-expected.bin')).read_bytes()
 binary=compile('preview-'+opt[1:],PREVIEW_STEMS,'test_scan_preview.c',opt);assert run('preview-'+opt,[binary])==PREVIEW_MESSAGE
 assert run('zoom-'+opt,[binary,'--zoom'],(work/'zoom-input.bin').read_bytes())==(work/'zoom-expected.bin').read_bytes()
 result=run('preview-corpus-'+opt,[binary,'--vectors',str(work/'preview-corpus.bin')]);assert result.endswith(b' output bytes passed; synthetic only\n')
binary=compile('bound',STEMS,'test_capture_win32.c','-O2',('-DSW_TEST_API',))
for case in CASES+HIDDEN_CASES:run('bound-'+case,[binary,case])
for case,mode,name,offset,n,sha in REFERENCES:
 expected=(work/name).read_bytes()[offset:offset+n];assert pin(expected)['sha256']==sha;assert run('reference-'+case,[binary,case,mode])==expected
assert all(pin((work/n).read_bytes())['sha256']==h for n,h in PINS.items())
print(json.dumps(dict(result='PASS-ARMv6-finite-pending-transfers-and-existing-bound-UI',directory=str(work),source_pins=PINS,commands=commands,artifacts=artifacts,pending_flows_per_optimization=96,pending_additional_cases_per_optimization=12,pending_original_reference_rows_per_optimization=42,image_list_steps_per_optimization=3070,selected_layout_cases_per_optimization=672,pixel_cases_per_optimization=2240,mils_cases_per_optimization=360,receiver_cases_per_optimization=1750,UI_cases=974,new_crop_UI_cases=64,hidden_no_crop_cases=8,reference_cases=len(REFERENCES),old_UI_readout_snapshots=19712,old_UI_reference_images=240,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False,seconds=time.monotonic()-started)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='Authorized uid1000 ARMv6 finite PendingXfers multi-page transfer/palette/retirement, real pthread publication, failed ownership, partial reset, queued-pixel alias checks and42 original reference rows, plus existing O0/O2 scanned image vector3070 steps and ownership/quarantine, plus selected-region ownership/publication and672 original Layout cases, plus crop/packed-tail/mils/receiver and retained-preview fallback tests, original preview corpus,974 UI flows including4 new list reset/master release-failure paths/824 reference flows plus8 hidden no-crop transfers. Synthetic only; no root, USB, scanner START, services, documents or VM actions.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==11 and len(result['commands'])==1043
    target=work/'binaries';target.mkdir(mode=0o700)
    for n,p in result['artifacts'].items():raw=base64.b64decode(p.pop('data'),validate=True);assert pin(raw)==p;(target/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes())['sha256']==pins[n] for n in names)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
