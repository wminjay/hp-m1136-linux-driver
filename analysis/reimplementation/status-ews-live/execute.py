"""Run the reviewed fixed native EWS probe once on the authorized Pi."""
from pathlib import Path
import ast
import base64
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tools import print_first_page_root_client as client
from tools.print_pi_first_page_prepare import exchange

HERE = Path(__file__).resolve().parent


def main():
    prep = HERE/'preparation'
    receipt = json.loads((prep/'ssh-result.json').read_bytes())
    raw = (prep/'ssh.stdout').read_bytes()
    assert receipt['ssh_wait'] == 0 and not (prep/'ssh.stderr').read_bytes()
    assert receipt['ssh.stdout'] == dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    ready = json.loads(raw)
    assert ready['result'] == 'native-EWS-live-probe-prepared'
    assert all(row['wait'] == 0 for row in ready['commands'])
    assert ready['plan_only'] == dict(plan_only=True, operation='fixed-consumables-GET', usb_opened=False)
    for name, pin in ready['source_pins'].items():
        path = HERE/'probe.c' if name == 'probe.c' else ROOT/'driver_reimplementation/native'/name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == pin
    payload = client.payload_from_sources({name:(ROOT/(name.replace('.', '/')+'.py')).read_bytes() for name in client.MODULES})
    bootstrap = client.bootstrap(len(payload), hashlib.sha256(payload).hexdigest(), '0'*64)
    sentinel = '\nsys.stdout.buffer.write('
    assert bootstrap.count(sentinel) == 1
    root_source = (HERE/'root_query.py').read_bytes()
    expected = {k:ready[k] for k in ('directory', 'address', 'source_pins', 'binary_sha256')}
    program = bootstrap.split(sentinel)[0] + '\nexec(compile(bytes.fromhex(' + repr(root_source.hex()) + '),"<sealed-native-EWS-query>","exec"))\n'
    program += 'result=run(' + repr(expected) + ')\nprint(json.dumps(result,sort_keys=True),flush=True)\n'
    program += 'raise SystemExit(0 if result["result"]=="native-query-window-finished" else 2)\n'
    ast.parse(program, feature_version=(3,11))
    assert len(program.encode()) < 120000
    work = HERE/'execution'
    work.mkdir(mode=0o700, exist_ok=False)
    (work/'admin-program.py').write_text(program)
    (work/'expected.json').write_text(json.dumps(expected, indent=2)+'\n')
    (work/'root-source-pins.json').write_text(json.dumps({
        **{name:hashlib.sha256((ROOT/(name.replace('.', '/')+'.py')).read_bytes()).hexdigest() for name in client.MODULES},
        'root_query.py':hashlib.sha256(root_source).hexdigest()}, indent=2)+'\n')
    remote = ('PROGRAM='+repr(program)+'\nPAYLOAD='+repr(base64.b64encode(payload).decode())+'\n').encode()+b'''
import base64,json,os,subprocess,sys
assert os.getuid()==os.geteuid()==1000 and sys.flags.isolated and sys.flags.no_site
child=subprocess.Popen(('/usr/bin/sudo','-n','--','/usr/bin/env','-i','PATH=/usr/bin:/bin','LANG=C','LC_ALL=C',
 '/usr/bin/python3.11','-I','-S','-B','-c',PROGRAM),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
 close_fds=True,cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
try:out,err=child.communicate(base64.b64decode(PAYLOAD,validate=True))
finally:
 if child.returncode is None:child.wait()
print(json.dumps(dict(stage='native-EWS-root-returned',root_wait=child.returncode,root_stdout=out.decode('ascii'),
 root_stderr=err.decode('ascii','replace')),sort_keys=True),flush=True)
raise SystemExit(child.returncode if child.returncode else bool(err))
'''
    return exchange(work, remote, scope='one fixed native consumables GET through current nse_linux_run; sealed live idle survey, pause four fixed units, zero holders, uid1000 synchronous native probe, actual wait, known release/close/dispose, restore original active services; no print/scan image/cancel/reset/detach/retry')


if __name__ == '__main__':
    raise SystemExit(main())
