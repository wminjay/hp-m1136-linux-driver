"""Compile and execute synthetic preview vectors on ordinary ARMv6 uid1000."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,runpy,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);names=['driver_reimplementation/native/'+n for n in runpy.run_path(str(ROOT/'tools/build_preview_win32.py'))['SOURCES']]+['test_scan_preview.c'];files={};pins={}
 for name in names:
  raw=(ROOT/name).read_bytes();p=work/'sources'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[name]=base64.b64encode(raw).decode();pins[name]=hashlib.sha256(raw).hexdigest()
 corpus=(HERE/'original-corpus.bin').read_bytes();files['original-corpus.bin']=base64.b64encode(corpus).decode();pins['original-corpus.bin']=hashlib.sha256(corpus).hexdigest();(work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');name='scan-shrink-preview-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nRUN_NAME='+repr(name)+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,time
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={}
for name,encoded in FILES.items():
 p=work/name;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);raw=base64.b64decode(encoded,validate=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400);pins[name]=hashlib.sha256(raw).hexdigest()
def run(label,argv):
 start=time.monotonic();r=subprocess.run(argv,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
 row=dict(label=label,args=argv,wait=r.returncode,seconds=time.monotonic()-start)
 for n in ('stdout','stderr'):
  raw=getattr(r,n);(work/(label+'.'+n)).write_bytes(raw);row[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10));assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode());return r.stdout
native=work/'driver_reimplementation/native';stems=['twain_preview','scan_shrink','scan_indexed_frame','scan_adaptive','scan_indexed','twain_resample','twain_color'];base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-I'+str(native)]
for opt in ('-O0','-O2'):
 label=opt[1:];objects=[]
 for i,source in enumerate([str(native/(stem+'.c')) for stem in stems]+['test_scan_preview.c']):
  obj=str(work/(label+'-'+str(i)+'.o'));run('compile-'+label+'-'+str(i),base+[opt,'-c',source,'-o',obj]);objects.append(obj)
 binary=work/('preview-'+label);run('link-'+label,base+objects+['-o',str(binary)]);binary.chmod(0o500)
 assert run('unit-'+label,[str(binary)])==b'17 preview fit, shrink, preparation and ownership groups passed; synthetic only'+bytes([10])
 assert run('vectors-'+label,[str(binary),'--vectors',str(work/'original-corpus.bin')])==b'1563 original vector records, 98789 output bytes passed; synthetic only'+bytes([10])
 raw=binary.read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40;artifacts[binary.name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-preview-fit-shrink-and-preparation',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,unit_groups_per_build=17,original_vector_records_per_build=1563,output_bytes_per_build=98789,builds=2,uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 preview -O0/-O2 builds,17 unit groups and1563 acquired synthetic vector records/98789 output bytes each. No sudo, USB, services, documents or Windows/VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==22;target=work/'binaries';target.mkdir(mode=0o700)
 for name,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=target/name;p.write_bytes(raw);p.chmod(0o400)
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts')}));return 0
if __name__=='__main__':raise SystemExit(main())
