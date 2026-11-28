"""Verify the changed Gray8 capture path on ARMv6 with proven object reuse.
Relink the prior objects and require the archived ELF byte-for-byte before
reuse. Preprocessor dependency hashes decide which current objects rebuild.
No scan, OS service, Windows VM or user document access is involved.
"""
from pathlib import Path
import ast,base64,datetime,hashlib,json,runpy,secrets,sys,zlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def sha(raw):return hashlib.sha256(raw).hexdigest()
def main():
    from tools.build_capture_win32 import SOURCES
    prior=json.loads((HERE/'colors-pi-20261128-003942-dce6b8/result.json').read_bytes());test=runpy.run_path(str(ROOT/'test_capture_win32.py'));rows=json.loads((HERE/'gray-palette-cases.json').read_bytes());wire=(HERE/'original-gray-palette-vectors.bin').read_bytes();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3);work=HERE/('gray-pi-'+stamp);work.mkdir(mode=0o700)
    names=['driver_reimplementation/native/'+n for n in SOURCES]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h'];files={n:(ROOT/n).read_bytes() for n in names};files.update({'gray-cases.json':json.dumps(rows).encode(),'gray-expected.bin':wire});pins={n:sha(raw) for n,raw in files.items()}
    for n,raw in files.items():
        p=work/'sources'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');cases=tuple(c for c in test['CASES'] if c.startswith(('high-gray-','edit-gray-')))+('native-gray','file-gray','dark-gray-native','bright-gray-memory','dark-gray-memory','ui-preview-gray','ui-final-gray','orient-1-5-0-1','native-rgb','memory-bw','file-bw','indexed-0-0','ui-color-5-2-rgb','color-3-5-0-1-2')
    constants=dict(FILES={n:base64.b64encode(zlib.compress(raw,9)).decode() for n,raw in files.items()},PINS=pins,PRIOR_PINS=prior['source_pins'],PRIOR_DIRECTORY=prior['directory'],PRIOR_ELF=prior['artifacts']['bound-O2'],PRIOR_LINK=next(c['argv'] for c in prior['commands'] if c['label']=='link-bound'),STEMS=test['STEMS'],CASES=cases,RUN_NAME='twain-gray-palette-'+stamp)
    program=('\n'.join(k+'='+repr(v) for k,v in constants.items())+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,shlex,stat,struct,subprocess,zlib
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);old=Path(PRIOR_DIRECTORY);assert old.parent==parent;oldinfo=old.lstat();assert stat.S_ISDIR(oldinfo.st_mode) and oldinfo.st_uid==1000 and not oldinfo.st_mode&0o077
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
assert pin((old/'bound-O2').read_bytes())==PRIOR_ELF
for name,encoded in FILES.items():
 raw=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(raw)['sha256']==PINS[name];p=work/name;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400)
commands=[]
def run(label,argv,data=None):
 r=subprocess.run(argv,cwd=work,input=data,capture_output=True,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=240);commands.append(dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr)));(work/'commands.json').write_text(json.dumps(commands,indent=2)+'\n');assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr[:3000]);return r.stdout
compiler=run('compiler-version',['/usr/bin/gcc','--version']).decode();objects=[v for v in PRIOR_LINK if v.endswith('.o')];assert len(objects)==len(STEMS)+1
for p in objects:
 path=Path(p);info=path.lstat();assert path.parent==old and stat.S_ISREG(info.st_mode) and info.st_uid==1000 and not info.st_mode&0o022
verify=work/'prior-relinked';argv=list(PRIOR_LINK);argv[argv.index('-o')+1]=str(verify);run('verify-prior-objects',argv);assert pin(verify.read_bytes())==PRIOR_ELF
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-DSW_TEST_API','-I'+str(native)];linked=[];decisions=[]
for i,name in enumerate(['driver_reimplementation/native/'+n+'.c' for n in STEMS]+['test_capture_win32.c']):
 source=str(native/Path(name).name) if name.startswith('driver_reimplementation/') else name;raw=run('dependencies-'+str(i),base+['-MM',source]);text=raw.replace(bytes([92,10]),b' ').decode();dependencies=[]
 for word in shlex.split(text.split(':',1)[1]):
  path=Path(word);path=path if path.is_absolute() else work/path;logical=str(path.relative_to(work));assert logical in PINS;dependencies.append(logical)
 changed=[n for n in dependencies if PRIOR_PINS.get(n)!=PINS[n]];obj=work/('current-'+str(i)+'.o')
 if changed:run('compile-current-'+str(i),base+['-O2','-c',source,'-o',str(obj)])
 else:
  raw=Path(objects[i]).read_bytes();obj.write_bytes(raw);obj.chmod(0o400)
 decisions.append(dict(source=name,dependencies=dependencies,changed_dependencies=changed,recompiled=bool(changed),object=pin(obj.read_bytes())));linked.append(str(obj))
assert {Path(d['source']).name for d in decisions if d['recompiled']}=={'scanner_capture_win32.c','test_capture_win32.c'}
binary=work/'bound-O2';run('link-current',base+linked+['-o',str(binary)]);binary.chmod(0o500);raw=binary.read_bytes();assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
rows=json.loads((work/'gray-cases.json').read_bytes());wire=(work/'gray-expected.bin').read_bytes();images={}
for row in rows:
 gold=wire[row['offset']:row['offset']+row['bytes']];assert pin(gold)==dict(bytes=row['bytes'],sha256=row['sha256']);actual=run(row['case'],[str(binary),row['case'],'--dump-orientation']);assert actual==gold,row['case'];images[row['case']]=base64.b64encode(actual).decode()
for case in CASES:assert run(case,[str(binary),case])==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in PINS.items())
print(json.dumps(dict(result='PASS-ARMv6-Gray8-palette-fidelity-and-prior-gray-regressions',directory=str(work),source_pins=PINS,commands=commands,compiler=compiler,prior_ELF=PRIOR_ELF,prior_relinked_byte_identical=True,object_decisions=decisions,recompiled_objects=2,reused_objects=len(decisions)-2,artifact=dict(**pin(raw),data=base64.b64encode(raw).decode()),images=images,gray_palette_cases=len(rows),regression_cases=len(CASES),root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,stage_complete=False,driver_complete=False)),flush=True)
'''
    ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='Ordinary ARMv6 synthetic Gray8 validation. Verify prior objects by byte-identical relink, check every current preprocessor dependency, rebuild the two changed objects, then72 exact Native/FILE/MEMORY transfers and prior gray/color controls. No sudo, USB, services, documents, VM or Windows execution.')
    if rc:return rc
    result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and result['prior_relinked_byte_identical'] and len(result['images'])==72 and result['recompiled_objects']==2
    target=work/'images';target.mkdir(mode=0o700)
    for name,item in result.pop('images').items():(target/name).write_bytes(base64.b64decode(item,validate=True))
    artifact=result['artifact'];raw=base64.b64decode(artifact.pop('data'),validate=True);assert dict(bytes=len(raw),sha256=sha(raw))==artifact;(work/'bound-O2').write_bytes(raw)
    for n in names:assert sha((ROOT/n).read_bytes())==pins[n],n
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','object_decisions')},indent=2));print(str(work));return 0
if __name__=='__main__':raise SystemExit(main())
