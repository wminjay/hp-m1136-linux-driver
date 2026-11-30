"""Execute one prepared capture after current non-sensitive source information.

No package update, marker removal, fallback or retry. The prepared package
already contains the complete reviewed operation; root runs sealed helpers and
the actual scanner child always runs as uid 1000.
"""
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

from tools import scan_capture_package as package
from tools import print_first_page_root_client as client
from tools.scan_pi_capture_prepare import ROOT_MODULES,model_suite
from tools.print_pi_first_page_prepare import ROOT,exchange,save


def review_prepared(prepared):
    prepared=prepared.resolve(strict=True)
    package.need(prepared.parent==(ROOT/'analysis/reimplementation/scan-usb/capture-entry-prep').resolve(strict=True),'known preparation')
    receipt=json.loads((prepared/'ssh-result.json').read_bytes());raw=(prepared/'ssh.stdout').read_bytes()
    package.need(receipt['ssh_wait']==0 and not (prepared/'ssh.stderr').read_bytes() and
                 receipt['ssh.stdout']==dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()),'completed preparation receipt')
    rows=[json.loads(line) for line in raw.splitlines()]
    package.need(len(rows)==2 and rows[0]['stage']=='capture-entry-model-tests' and rows[0]['returncode']==0,'actual model tests')
    ready=rows[1];p=ready['plan'];package.rgb_qualification_reference(p)
    _,expected_tests=model_suite(p['capture'].get('profile'))
    package.need(ready['stage']=='capture-entry-prepared' and ready['model_tests']==dict(tests=expected_tests,success=True,skips=0) and
        ready['execution_consumed'] is False and ready['root_invocations']==0 and ready['scan_started'] is False,'reviewed capture entry')
    files={name:(prepared/'package'/name).read_bytes() for name in package.FILES if name!='libscan_usb_linux.so'}
    for name in package.SOURCES:package.need((ROOT/name).read_bytes()==files[name],'source differs from prepared capture')
    roots=json.loads(files['root-sources.json'])
    package.need(tuple(roots)==tuple(sorted(ROOT_MODULES)) and all((ROOT/(name.replace('.','/')+'.py')).read_bytes().hex()==text
        for name,text in roots.items()),'sealed root source changed')
    payload=files['root-payload.json']
    expected_payload=client.payload_from_sources({name:(ROOT/(name.replace('.','/')+'.py')).read_bytes() for name in client.MODULES})
    package.need(payload==expected_payload,'sealed status/control sources changed')
    facts={name:dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),mode=0o400) for name,data in files.items()}
    facts['libscan_usb_linux.so']=dict(bytes=p['library_bytes'],sha256=p['library_sha256'],mode=0o500)
    expected=package.encoded(dict(schema='m1136-capture-package-v1',plan=p,files=facts))
    package.need(hashlib.sha256(expected).hexdigest()==ready['package_sha256'],'package pin and local reviewed files')
    return ready,payload,roots


def prepare_execution(prepared,source_kind):
    package.need(source_kind in ('non-sensitive','empty'),'current source information')
    ready,payload,roots=review_prepared(prepared)
    bootstrap=client.bootstrap(len(payload),hashlib.sha256(payload).hexdigest(),'0'*64)
    sentinel='\nsys.stdout.buffer.write(';package.need(bootstrap.count(sentinel)==1,'known source loader boundary')
    compressed=base64.b64encode(zlib.compress(package.encoded(roots),9))
    program=bootstrap.split(sentinel)[0]+'\nimport base64,zlib\nsources=json.loads(zlib.decompress(base64.b64decode('+repr(compressed)+',validate=True)))\n'
    program+='for name in '+repr(ROOT_MODULES)+':\n'
    program+=' parent,leaf=name.rsplit(".",1);source=bytes.fromhex(sources[name]);m=types.ModuleType(name);m.__package__=parent;m.__file__="<sealed:"+name+">"\n'
    program+=' sys.modules[name]=m;setattr(sys.modules[parent],leaf,m);exec(compile(source,m.__file__,"exec"),m.__dict__)\n'
    program+='executor=sys.modules["tools.scan_capture_root"]\n'
    program+='result=executor.run('+repr(ready['directory'])+','+repr(ready['package_sha256'])+','+repr(source_kind)+')\n'
    program+='print(json.dumps(result,sort_keys=True),flush=True)\nraise SystemExit(executor.exit_status(result))\n'
    ast.parse(program,feature_version=(3,11));package.need(len(program.encode())<120000,'root argument byte bound')
    return ready,payload,program


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--prepared',required=True,type=Path)
    parser.add_argument('--source-kind',required=True,choices=('non-sensitive','empty'))
    args=parser.parse_args();os.umask(0o077)
    ready,payload,program=prepare_execution(args.prepared,args.source_kind)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/scan-usb/capture-execution'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    save(work,'prepared-reference.json',dict(evidence=str(args.prepared.resolve()),source_kind_declared=args.source_kind,**ready))
    (work/'admin-program.py').write_text(program)
    remote=('PROGRAM='+repr(program)+'\nPAYLOAD='+repr(base64.b64encode(payload).decode())+'\n').encode()+b'''
import base64,json,os,subprocess,sys
assert os.getuid()==os.geteuid()==1000 and sys.flags.isolated and sys.flags.no_site
child=subprocess.Popen(('/usr/bin/sudo','-n','--','/usr/bin/env','-i','PATH=/usr/bin:/bin','LANG=C','LC_ALL=C',
 '/usr/bin/python3.11','-I','-S','-B','-c',PROGRAM),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
 close_fds=True,cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
try:out,err=child.communicate(base64.b64decode(PAYLOAD,validate=True))
finally:
 if child.returncode is None:child.wait()
print(json.dumps(dict(stage='scan-root-returned',root_wait=child.returncode,root_stdout=out.decode('ascii'),
 root_stderr=err.decode('ascii','replace')),sort_keys=True),flush=True)
raise SystemExit(child.returncode if child.returncode else bool(err))
'''
    plan=ready['plan']['capture']
    status=exchange(work,remote,scope=f"one independent {plan['resolution_dpi']}dpi {plan['mode']} flatbed capture; current non-sensitive/empty source supplied; root idle/pause/holder checks; uid1000 GET match/LOCK/SET/START/frames/RELEASE/close; private image stays Pi; no retry")
    return status if status>=0 else 128-status


if __name__=='__main__':raise SystemExit(main())
