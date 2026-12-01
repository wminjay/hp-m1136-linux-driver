"""Execute one reviewed management package; never update or reuse its marker."""
import argparse
import ast
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets
import zlib
from tools import management_package as package
from tools import print_first_page_root_client as client
from tools.management_pi_prepare import ROOT_MODULES,MODELS,MODEL_TEST_COUNT
from tools.print_pi_first_page_prepare import ROOT,exchange,save


def review(prepared):
    prepared=prepared.resolve(strict=True)
    package.need(prepared.parent==(ROOT/'analysis/reimplementation/management-usb/preparation').resolve(strict=True),'known management preparation')
    receipt=json.loads((prepared/'ssh-result.json').read_bytes());raw=(prepared/'ssh.stdout').read_bytes()
    package.need(receipt['ssh_wait']==0 and not (prepared/'ssh.stderr').read_bytes() and
        receipt['ssh.stdout']==dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()),'completed management preparation')
    ready=json.loads(raw)
    package.need(ready['stage']=='management-prepared' and ready['model_tests']==dict(tests=MODEL_TEST_COUNT,success=True,skips=0) and
        ready['fake_scenarios']==123 and ready['usblp_fake_scenarios']==7 and
        ready['execution_consumed'] is False and ready['root_invocations']==0 and
        ready['usb_opened'] is False and all(c['returncode']==0 for c in ready['commands']),'reviewed build and model receipts')
    files={name:(prepared/'sources'/name).read_bytes() for name in package.FILES if not name.endswith('.so')}
    for name in set(package.SOURCES)|set(MODELS):
        package.need((ROOT/name).read_bytes()==(prepared/'sources'/name).read_bytes(),'source differs from prepared management')
    payload=files['root-payload.json'];expected=client.payload_from_sources({name:(ROOT/(name.replace('.','/')+'.py')).read_bytes() for name in client.MODULES})
    package.need(payload==expected,'root status/control sources changed')
    roots=json.loads(files['root-sources.json'])
    package.need(set(roots)==set(ROOT_MODULES) and all((ROOT/(name.replace('.','/')+'.py')).read_bytes().hex()==text
        for name,text in roots.items()),'sealed management root source changed')
    p=ready['plan'];facts={name:dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),mode=0o400) for name,data in files.items()}
    facts['libdevice_usb_linux.so']=dict(bytes=p['library_bytes'],sha256=p['library_sha256'],mode=0o500)
    manifest=package.encoded(dict(schema='m1136-management-package-v1',plan=p,files=facts))
    package.need(hashlib.sha256(manifest).hexdigest()==ready['package_sha256'],'independent management package pin')
    return ready,payload,roots


def sealed_loader(payload, roots):
    bootstrap=client.bootstrap(len(payload),hashlib.sha256(payload).hexdigest(),'0'*64)
    sentinel='\nsys.stdout.buffer.write(';package.need(bootstrap.count(sentinel)==1,'known sealed source boundary')
    compressed=base64.b64encode(zlib.compress(package.encoded(roots),9))
    program=bootstrap.split(sentinel)[0]+'\nimport base64,zlib\nsources=json.loads(zlib.decompress(base64.b64decode('+repr(compressed)+',validate=True)))\n'
    program+='for name in '+repr(ROOT_MODULES)+':\n'
    program+=' parent,_,leaf=name.rpartition(".");source=bytes.fromhex(sources[name]);m=types.ModuleType(name)\n'
    program+=' m.__package__=parent;m.__file__="<sealed:"+name+">";sys.modules[name]=m\n'
    program+=' if parent:setattr(sys.modules[parent],leaf,m)\n'
    program+=' exec(compile(source,m.__file__,"exec"),m.__dict__)\n'
    return program


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--prepared',type=Path,required=True)
    args=parser.parse_args();os.umask(0o077);ready,payload,roots=review(args.prepared)
    program=sealed_loader(payload,roots)
    program+='result=sys.modules["tools.management_root"].run('+repr(ready['directory'])+','+repr(ready['package_sha256'])+')\n'
    # Collection happens only after the owned child and service coordination
    # have returned. It reads private data and does not invoke a second query.
    program+='import base64,os\nartifacts={}\n'
    program+='if result["result"]=="management-window-finished":\n'
    program+=' d=os.open(result["output"],os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)\n'
    program+=' try:\n'
    program+='  for name in sorted(os.listdir(d)):\n'
    program+='   data=sys.modules["tools.scan_capture_package"].read(d,name,1000000,0o600);artifacts[name]=base64.b64encode(data).decode("ascii")\n'
    program+=' finally:os.close(d)\n'
    program+='root_files={}\n'
    program+='d=os.open('+repr(ready['directory']+'/root-control')+',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)\n'
    program+='try:\n'
    program+=' for name in ("events.jsonl","child.stdout","child.stderr"):\n'
    program+='  if name in os.listdir(d):root_files[name]=base64.b64encode(sys.modules["tools.scan_capture_package"].read(d,name,1000000,0o600,owner=0,group=0)).decode("ascii")\n'
    program+='finally:os.close(d)\n'
    program+='print(json.dumps(dict(result=result,artifacts=artifacts,root_files=root_files),sort_keys=True),flush=True)\n'
    program+='raise SystemExit(0 if result["result"]=="management-window-finished" else 2)\n'
    ast.parse(program,feature_version=(3,11));package.need(len(program.encode())<120000,'root argument bound')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/management-usb/execution'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    save(work,'prepared-reference.json',dict(evidence=str(args.prepared.resolve()),**ready));(work/'admin-program.py').write_text(program)
    remote=('PROGRAM='+repr(program)+'\nPAYLOAD='+repr(base64.b64encode(payload).decode())+'\n').encode()+b'''
import base64,json,os,subprocess,sys
assert os.getuid()==os.geteuid()==1000 and sys.flags.isolated and sys.flags.no_site
child=subprocess.Popen(('/usr/bin/sudo','-n','--','/usr/bin/env','-i','PATH=/usr/bin:/bin','LANG=C','LC_ALL=C',
 '/usr/bin/python3.11','-I','-S','-B','-c',PROGRAM),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
 close_fds=True,cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
try:out,err=child.communicate(base64.b64decode(PAYLOAD,validate=True))
finally:
 if child.returncode is None:child.wait()
print(json.dumps(dict(stage='management-root-returned',root_wait=child.returncode,root_stdout=out.decode('ascii'),
 root_stderr=err.decode('ascii','replace')),sort_keys=True),flush=True)
raise SystemExit(child.returncode if child.returncode else bool(err))
'''
    return 0 if exchange(work,remote,scope='one each of fixed PRINT INQUIRE power times and INFO status/pagecount, EWS consumables GET; sealed root idle/pause/holder checks, uid1000 USB, owned wait, verify local release/close, restore original services; private wire collection; no scan/print job/SET/reset/retry')==0 else 1


if __name__=='__main__':raise SystemExit(main())
