"""Run the frozen synthetic per-image routing corpus on ARMv6, ordinary uid."""
from pathlib import Path
import base64
import datetime
import hashlib
import json
import secrets
import sys
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from test_scan_image_edits import corpus, scroll_corpus, chain_corpus, MESSAGE
from tools.print_pi_first_page_prepare import exchange

SOURCES = ["driver_reimplementation/native/"+n for n in (
    "scan_image_edits.c", "scan_image_edits.h", "scan_image_list.c", "scan_image_list.h",
    "scan_edit_order.h", "twain_core.h")] + ["test_scan_image_edits.c"]


def pin(raw):
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def main():
    work = HERE / ("pi-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(3))
    work.mkdir(mode=0o700)
    files = {n: (ROOT/n).read_bytes() for n in SOURCES}
    tests = [(None, b"", MESSAGE), ("--vectors", *corpus()),
             ("--scrolls", *scroll_corpus()), ("--chain", *chain_corpus())]
    for index, (_, data, expected) in enumerate(tests):
        files[f"inputs/{index}.bin"] = data
        files[f"expected/{index}.bin"] = expected
    pins = {n: pin(raw) for n, raw in files.items()}
    for n, raw in files.items():
        dest = work/"sources"/n
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    prefix = dict(FILES={n: base64.b64encode(zlib.compress(raw, 9)).decode() for n, raw in files.items()},
                  PINS=pins, RUN_NAME="image-edits-"+work.name,
                  ARGS=[v[0] for v in tests])
    program = ("\n".join(k+"="+repr(v) for k, v in prefix.items())+"\n").encode() + br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,time,zlib
start=time.monotonic()
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');s=parent.lstat()
assert stat.S_ISDIR(s.st_mode) and s.st_uid==1000 and not s.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);commands=[];artifacts={}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
for n,encoded in FILES.items():
 raw=zlib.decompress(base64.b64decode(encoded,validate=True));assert pin(raw)==PINS[n]
 p=work/n;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400)
def run(label,args,data=None):
 r=subprocess.run(args,input=data,capture_output=True,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},timeout=120)
 row=dict(label=label,argv=args,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr));commands.append(row)
 with (work/'commands.jsonl').open('a') as f:f.write(json.dumps(row)+chr(10))
 assert r.returncode==0 and not r.stderr,(label,r.returncode,r.stderr[:4000])
 return r.stdout
native=work/'driver_reimplementation/native'
for opt in ('-O0','-O2'):
 binary=work/('image-edits-'+opt[1:])
 run('compile-'+opt,['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror',opt,'-I'+str(native),str(native/'scan_image_edits.c'),str(native/'scan_image_list.c'),'test_scan_image_edits.c','-o',str(binary)])
 binary.chmod(0o500);raw=binary.read_bytes()
 assert raw[:7]==bytes((127,69,76,70,1,1,1)) and struct.unpack_from('<H',raw,18)[0]==40
 artifacts[binary.name]=dict(**pin(raw),data=base64.b64encode(raw).decode())
 for i,arg in enumerate(ARGS):
  args=[str(binary)]+([arg] if arg else [])
  assert run(opt+'-'+str(i),args,(work/f'inputs/{i}.bin').read_bytes())==(work/f'expected/{i}.bin').read_bytes()
assert all(pin((work/n).read_bytes())==v for n,v in PINS.items())
print(json.dumps(dict(result='PASS-ARMv6-original-image-edit-routing-and-selection',directory=str(work),files=PINS,commands=commands,artifacts=artifacts,seconds=time.monotonic()-start,root_invocations=0,USB_opened=False,scanner_START=False,services_modified=False,documents_accessed=False,VM_mutations=False,driver_complete=False)))
'''
    rc = exchange(work, program, scope="ordinary uid1000 synthetic image edit/list compilation and frozen memory-only corpus; no hardware or service access")
    if rc:
        return rc
    result = json.loads((work/"ssh.stdout").read_bytes())
    assert result["files"] == pins and len(result["commands"]) == 10 and len(result["artifacts"]) == 2
    out = work/"binaries"
    out.mkdir(mode=0o700)
    for n, v in result["artifacts"].items():
        raw = base64.b64decode(v.pop("data"), validate=True)
        assert pin(raw) == v
        (out/n).write_bytes(raw)
    assert all(pin((ROOT/n).read_bytes()) == pins[n] for n in SOURCES)
    (work/"result.json").write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps({k: v for k, v in result.items() if k not in ("files", "commands", "artifacts")}, indent=2))
    print(work)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
