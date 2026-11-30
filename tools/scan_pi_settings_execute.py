"""Execute one built fixed GET query, with sealed maintenance and no scan start."""
import argparse
import ast
import base64
import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets

from tools import print_first_page_root_client as client
from tools.print_pi_first_page_prepare import ROOT,exchange,save
from tools.scan_pi_settings_prepare import SOURCES


def need(value,reason):
    if not value:raise ValueError(reason)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--prepared',type=Path,required=True)
    args=parser.parse_args();os.umask(0o077)
    prepared=args.prepared.resolve(strict=True)
    need(prepared.parent==(ROOT/'analysis/reimplementation/scan-usb/pi-build').resolve(strict=True),'known preparation')
    receipt=json.loads((prepared/'ssh-result.json').read_bytes());raw=(prepared/'ssh.stdout').read_bytes()
    need(receipt['ssh_wait']==0 and not (prepared/'ssh.stderr').read_bytes() and
         receipt['ssh.stdout']==dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()),'completed build receipt')
    built=json.loads(raw)
    need(built.get('build_only',False) is False,'build-only evidence does not prepare a settings execution')
    need(built['stage']=='scan-settings-build-reviewed' and built['fake_scenarios']==37 and
         built['production_executions']==0 and all(c['returncode']==0 for c in built['commands']),'reviewed real binary')
    for name in SOURCES:
        need((ROOT/name).read_bytes()==(prepared/'source'/name).read_bytes() and
             hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==built['source_pins'][Path(name).name],'native source changed')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/scan-usb/settings-query'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    sources={n:(ROOT/(n.replace('.','/')+'.py')).read_bytes() for n in client.MODULES}
    payload=client.payload_from_sources(sources);payload_pin=hashlib.sha256(payload).hexdigest()
    source=(ROOT/'tools/scan_settings_root.py').read_bytes();ast.parse(source,feature_version=(3,11))
    # Reuse the existing sealed-source loader, ending before its print-only
    # actor entry. No print BEGIN/ISSUE/ARM or formal registry is invoked.
    bootstrap=client.bootstrap(len(payload),payload_pin,'0'*64)
    sentinel='\nsys.stdout.buffer.write('
    need(bootstrap.count(sentinel)==1,'known neutral source-loader boundary')
    program=bootstrap.split(sentinel)[0]+'\n'
    program+='source=bytes.fromhex('+repr(source.hex())+')\n'
    program+='namespace={"__name__":"sealed_scan_settings_query"}\nexec(compile(source,"<sealed-scan-query>","exec"),namespace)\n'
    program+='result=namespace["run"]('+repr(built['directory'])+','+repr(built['backend_sha256'])+','+str(built['backend_bytes'])+','+str(built['address'])+')\n'
    program+='print(json.dumps(result,sort_keys=True),flush=True)\nraise SystemExit(0 if result["result"]=="independent-get-settings-returned" else 2)\n'
    ast.parse(program,feature_version=(3,11))
    for name,data in sources.items():
        target=work/'source'/(name.replace('.','/')+'.py');target.parent.mkdir(mode=0o700,parents=True,exist_ok=True);target.write_bytes(data)
    (work/'admin-source.py').write_bytes(source);(work/'admin-program.py').write_text(program)
    save(work,'build-reference.json',dict(preparation=str(prepared),**built))
    save(work,'source-pins.json',dict(root_sha256=hashlib.sha256(source).hexdigest(),payload_sha256=payload_pin,
                                   modules={n:hashlib.sha256(d).hexdigest() for n,d in sources.items()}))
    remote=('PROGRAM='+repr(program)+'\nPAYLOAD='+repr(base64.b64encode(payload).decode())+'\n').encode()+b'''
import base64,json,os,subprocess,sys
assert os.getuid()==os.geteuid()==1000 and sys.flags.isolated and sys.flags.no_site
child=subprocess.Popen(('/usr/bin/sudo','-n','--','/usr/bin/env','-i','PATH=/usr/bin:/bin','LANG=C','LC_ALL=C',
    '/usr/bin/python3.11','-I','-S','-B','-c',PROGRAM),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
    close_fds=True,cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
try:out,err=child.communicate(base64.b64decode(PAYLOAD,validate=True))
finally:
    if child.returncode is None:child.wait()
print(json.dumps(dict(stage='root-query-returned',root_wait=child.returncode,root_stdout=out.decode('ascii'),
    root_stderr=err.decode('ascii','replace')),sort_keys=True),flush=True)
raise SystemExit(child.returncode if child.returncode else bool(err))
'''
    return 0 if exchange(work,remote,scope='one fixed independent GET6 settings query as uid1000; sealed root pauses four idle units, checks holders, restores original active set after matching normal result; no defaults/reset/scan/image')==0 else 1


if __name__=='__main__':raise SystemExit(main())
