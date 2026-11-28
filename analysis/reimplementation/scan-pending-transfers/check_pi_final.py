"""Current revision on ARMv6: finite queue, preview flag and actual worker.

Previous full bound snapshots remain separate. No root or device operations.
"""
from pathlib import Path
import ast,base64,datetime,hashlib,json,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
from test_twain_pending import CASES as PENDING_CASES
from test_twain_settings_ui import CASES as SETTINGS_CASES
from test_twain_async import CASES as ASYNC_CASES
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('pi-final-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    native=ROOT/'driver_reimplementation/native'
    paths=sorted(native.glob('*.h'))+[native/(s+'.c') for s in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_async_win32')]+[ROOT/('test_twain_'+s+'.c') for s in ('pending','settings_ui','async','core')]
    files={str(p.relative_to(ROOT)):p.read_bytes() for p in paths}
    original=json.loads((HERE/'original-reference.json').read_bytes());rows=[]
    for r in original['GET']:
        if r['state'] in (4,5,6,7) and r['thread']==0:
            rows.append(((1,r['state'],r['count'],r['preview_done_flag'],0),(r['return_code'],r['condition'],int.from_bytes(bytes.fromhex(r['pending_bytes'])[:2],'little'),r['state'],0xa5a5a5a5,0)))
    for r in original['rows']:
        if r['state'] in (6,7) and not r['cancel'] and not r['receiving'] and not r['live'] and (r['op']=='ENDXFER' or not r['active']):
            rows.append(((0x701 if r['op']=='ENDXFER' else 7,r['state'],r['queued'],1,r['active']),(r['return_code'],r['condition'],r['output_count'],r['next_state'],0xa5a5a5a5,len(r['released']))))
    assert len(rows)==42
    files['pending-input.txt']=''.join(' '.join(map(str,args))+'\n' for args,_ in rows).encode()
    files['pending-expected.txt']=''.join(' '.join(map(str,expected))+'\n' for _,expected in rows).encode()
    pins={n:pin(raw)['sha256'] for n,raw in files.items()}
    for n,raw in files.items():p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    constants=dict(FILES={n:base64.b64encode(zlib.compress(raw,9)).decode() for n,raw in files.items()},PINS=pins,PENDING_CASES=PENDING_CASES,SETTINGS_CASES=SETTINGS_CASES,ASYNC_CASES=ASYNC_CASES,RUN_NAME='pending-final-'+work.name)
    program=('\n'.join(k+'='+repr(v) for k,v in constants.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,time,zlib
started=time.monotonic();assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');st=parent.lstat();assert stat.S_ISDIR(st.st_mode) and st.st_uid==1000 and not st.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);commands=[];artifacts={}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
for n,encoded in FILES.items():
 raw=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(raw)['sha256']==PINS[n];p=work/n;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400)
def run(label,args,data=None):
 r=subprocess.run(args,input=data,capture_output=True,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=300);record=dict(label=label,argv=args,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr));commands.append(record)
 with (work/'commands.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
 assert r.returncode==0 and not r.stderr,(label,r.returncode,r.stderr[:4000]);return r.stdout
native=work/'driver_reimplementation/native'
for label,opts,stems,source,cases in (
 ('pending-O0',['-O0'],('twain_core','twain_scan_settings','twain_dib','twain_file'),'test_twain_pending.c',PENDING_CASES),
 ('pending-O2',['-O2'],('twain_core','twain_scan_settings','twain_dib','twain_file'),'test_twain_pending.c',PENDING_CASES),
 ('settings-O0',['-O0'],('twain_core','twain_scan_settings','twain_dib','twain_file'),'test_twain_settings_ui.c',SETTINGS_CASES),
 ('settings-O2',['-O2'],('twain_core','twain_scan_settings','twain_dib','twain_file'),'test_twain_settings_ui.c',SETTINGS_CASES),
 ('async-O2',['-O2','-DSW_TEST_API'],('twain_core','twain_scan_settings','twain_dib','twain_file','twain_async_win32'),'test_twain_async.c',ASYNC_CASES),
 ('core-O2',['-O2'],('twain_core','twain_scan_settings','twain_dib','twain_file'),'test_twain_core.c',('',))):
 binary=work/label;run('compile-'+label,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-pthread',*opts,'-I'+str(native),*[str(native/(s+'.c')) for s in stems],source,'-o',str(binary)]);binary.chmod(0o500)
 raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40;artifacts[label]=dict(**pin(raw),data=base64.b64encode(raw).decode())
 for case in cases:
  actual=run(label+'-'+case,[str(binary),case] if case else [str(binary)])
  if label.startswith('pending'):expected=(case+' pending transfer ownership passed; synthetic pages only\n').encode()
  elif label.startswith('settings'):expected=(case+' settings lifecycle passed; synthetic only\n').encode()
  elif label.startswith('async'):expected=(case+' async capture passed; real pthread, synthetic provider\n').encode()
  else:expected=b'12 native TWAIN groups passed; synthetic snapshots only\n'
  assert actual==expected
 if label.startswith('pending'):assert run(label+'-reference',[str(binary),'reference'],(work/'pending-input.txt').read_bytes())==(work/'pending-expected.txt').read_bytes()
assert all(pin((work/n).read_bytes())['sha256']==v for n,v in PINS.items())
print(json.dumps(dict(result='PASS-current-ARMv6-pending-preview-flag-and-worker-lifecycle',directory=str(work),source_pins=PINS,commands=commands,artifacts=artifacts,pending_flows_per_optimization=96,pending_extra_cases_per_optimization=12,original_reference_rows_per_optimization=42,settings_cases_per_optimization=len(SETTINGS_CASES),async_cases=len(ASYNC_CASES),core_groups=12,root_invocations=0,USB_opened=False,scanner_START=False,services_modified=False,documents_accessed=False,VM_mutations=False,Windows_execution=False,full_bound_UI_rebuilt_in_this_job=False,driver_complete=False,seconds=time.monotonic()-started)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='Authorized uid1000 ARMv6 current finite PendingXfers queue/three transfers/four formats/64MiB budget/alias guards/EOJ/reference42, Preview-to-Accept unknown flag and actual pthread worker/ownership lifecycle. Six synthetic ELF binaries only; no root, USB, START, services, documents or VM.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['artifacts'])==6
    target=work/'binaries';target.mkdir(mode=0o700)
    for n,v in result['artifacts'].items():raw=base64.b64decode(v.pop('data'),validate=True);assert pin(raw)==v;(target/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes())['sha256']==pins[n] for n in files if n.startswith(('driver_reimplementation/','test_')))
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')},indent=2));print(work);return 0
if __name__=='__main__':raise SystemExit(main())
