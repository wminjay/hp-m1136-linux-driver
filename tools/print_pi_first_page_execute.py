"""Run one separately authorized fixed-page attempt from a completed Pi review.

Never prepares, silently updates, resets a marker or retries a prior attempt.
The reviewed scope includes root maintenance and one real USB submission.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import resource
import secrets

from tools import print_first_page_entry as entry
from tools.print_pi_first_page_prepare import ROOT, exchange, save


def need(value,why):
    if not value:raise ValueError(why)


def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--prepared',required=True,type=Path)
    args=parser.parse_args();os.umask(0o077);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    prepared=args.prepared.resolve(strict=True)
    need(prepared.parent==(ROOT/'analysis/reimplementation/print-usb/first-page-run-prep').resolve(strict=True),'known preparation evidence')
    summary=json.loads((prepared/'package-summary.json').read_bytes());manifest=(prepared/'package/package.json').read_bytes()
    need(sha(manifest)==summary['package_sha256'],'local package changed')
    files={name:(prepared/'package'/name).read_bytes() for name in entry.FILES}
    need(entry.package_manifest(files)==manifest,'fixed source package changed')
    need(all((ROOT/n).read_bytes()==data for n,data in files.items() if n.endswith('.py')),'working source differs from reviewed package')
    receipt=json.loads((prepared/'ssh-result.json').read_bytes());intent=json.loads((prepared/'ssh-intent.json').read_bytes())
    need(receipt['ssh_wait']==0 and not (prepared/'ssh.stderr').read_bytes() and
         sha((prepared/'remote.py').read_bytes())==intent['payload_sha256'],'preparation did not return cleanly')
    raw=(prepared/'ssh.stdout').read_bytes();need(receipt['ssh.stdout']==dict(bytes=len(raw),sha256=sha(raw)),'review receipt changed')
    rows=[json.loads(line) for line in raw.splitlines()]
    need(len(rows)==2 and rows[0]['directory']==summary['remote_directory'] and rows[1]['result']=='fixed-first-page-review-returned' and
         rows[1]['package_sha256']==summary['package_sha256'] and rows[1]['scope_sha256']==summary['scope_sha256'] and
         rows[1]['root_payload_sha256']==summary['root_payload_sha256'] and rows[1]['formal_attempt_consumed'] is False,'completed matching review required')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
    work=ROOT/'analysis/reimplementation/print-usb/first-page-execution'/stamp;work.mkdir(mode=0o700,parents=True,exist_ok=False)
    template=(ROOT/'tools/print_first_page_execute_remote.py').read_bytes();(work/'execute-template.py').write_bytes(template)
    program=('DIRECTORY='+repr(summary['remote_directory'])+'\nPACKAGE_SHA256='+repr(summary['package_sha256'])+
        '\nENTRY_SHA256='+repr(sha(files['tools/print_first_page_entry.py']))+'\n').encode()+template
    save(work,'package-reference.json',dict(preparation=str(prepared),**summary))
    return 0 if exchange(work,program,scope='one fixed 2807-byte A4/600dpi page; formal once; stop cups socket/path/service and AirSane; root issue; one USB attempt; original-active-only conditional restore; never retry unknown')==0 else 1


if __name__=='__main__':raise SystemExit(main())
