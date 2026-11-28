"""Archive the single pinned zero-transport refusal after Pi model validation."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import resource
import secrets

from tools import print_first_page_renew as renewal
from tools.print_pi_first_page_prepare import ROOT,exchange,save


def need(value,why):
    if not value:raise ValueError(why)


def sha(data):return hashlib.sha256(data).hexdigest()


def validated_model(path):
    path=path.resolve(strict=True)
    need(path.parent==(ROOT/'analysis/reimplementation/print-usb/authority-model-pi').resolve(strict=True),'known model evidence directory')
    result=json.loads((path/'ssh-result.json').read_bytes());intent=json.loads((path/'ssh-intent.json').read_bytes())
    need(result['ssh_wait']==0 and not (path/'ssh.stderr').read_bytes() and sha((path/'remote.py').read_bytes())==intent['payload_sha256'],
         'actual completed Linux model wait required')
    raw=(path/'ssh.stdout').read_bytes();need(result['ssh.stdout']==dict(bytes=len(raw),sha256=sha(raw)),'model output changed')
    rows=[json.loads(line) for line in raw.splitlines()]
    need(len(rows)==2 and rows[0]['success'] is True and rows[0]['skipped']==0 and rows[-1]['stage']=='complete' and
         rows[-1]['model']['positive_cases']==3 and rows[-1]['model']['profile']=='linux32-full-authority-syscall-model' and
         rows[-1]['real_registry_modified'] is False,'Linux32 positive and rename tests required')
    pins=json.loads((path/'source-pins.json').read_bytes())
    for name in ('tools/print_first_page_renew.py','driver_reimplementation/native/print_first_page_authority.c',
                 'driver_reimplementation/native/print_first_page_authority.h','tools/test_print_authority_linux_model.c'):
        need(sha((ROOT/name).read_bytes())==pins[name],'validated implementation changed')
    return path


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--validated-model',required=True,type=Path)
    args=parser.parse_args();model=validated_model(args.validated_model)
    os.umask(0o077);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/print-usb/epoch-renewal-pi'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    source=(ROOT/'tools/print_first_page_renew.py').read_bytes();case=renewal.case_bytes();case_pin=sha(case)
    (work/'admin-source.py').write_bytes(source);(work/'case.json').write_bytes(case)
    save(work,'operation.json',dict(authorization='pi你可以任意操作',model_evidence=str(model),source_sha256=sha(source),
        case_sha256=case_pin,old_registry_dev=45826,old_registry_ino=131774,archive=renewal.ARCHIVE,
        preserve_all_records=True,service_actions=0,device_actions=0))
    program=('SOURCE='+repr(source)+'\nSOURCE_SHA='+repr(sha(source))+'\nCASE_SHA='+repr(case_pin)+'\n').encode()+r'''
import hashlib,json,os,subprocess,sys
def need(v,s):
 if not v:raise ValueError(s)
need(os.getuid()==os.geteuid()==1000 and sys.flags.isolated and sys.flags.no_site and os.getcwd()=='/','ordinary administration wrapper')
need(hashlib.sha256(SOURCE).hexdigest()==SOURCE_SHA,'sealed administration source')
code='exec(compile(bytes.fromhex('+repr(SOURCE.hex())+'),"<sealed-known-denial-renewal>","exec"))\n'
code+='r=renew(reviewed_case_sha256='+repr(CASE_SHA)+')\nprint(encoded(r).decode(),flush=True)\n'
r=subprocess.run(('/usr/bin/sudo','-n','--','/usr/bin/env','-i','PATH=/usr/bin:/bin','LANG=C','LC_ALL=C',
 '/usr/bin/python3.11','-I','-S','-B','-c',code),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,cwd='/',
 env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
print(json.dumps(dict(stage='root-renewal-returned',root_wait=r.returncode,root_stdout=r.stdout.decode('ascii','replace'),
 root_stderr=r.stderr.decode('ascii','replace'),source_sha256=SOURCE_SHA,case_sha256=CASE_SHA),sort_keys=True),flush=True)
need(r.returncode==0 and not r.stderr and 0<len(r.stdout)<=8192,'administrative result unknown or failed; never retry')
receipt=json.loads(r.stdout)
need(receipt.get('result')=='known-denial-epoch-renewal-calls-returned' and receipt.get('case_sha256')==CASE_SHA,'administrative receipt differs')
print(json.dumps(dict(stage='complete',receipt=receipt,root_wait=r.returncode),sort_keys=True),flush=True)
'''.encode()
    return 0 if exchange(work,program,scope='root archive exact known zero-transport refusal without overwrite/delete; preserve old inode/files; create one new empty registry epoch; no services or USB')==0 else 1


if __name__=='__main__':raise SystemExit(main())
