# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify or run a prepared strip through a sealed privileged Pi entry."""
import argparse
import ast
import base64
import datetime
import json
import os
from pathlib import Path
import secrets

from tools import print_first_page_root_client as client
from tools import scan_pi_strip_capture_prepare as prepare
from tools import scan_pi_strip_readdress as readdress
from tools import scan_strip_package as package
from tools.print_pi_first_page_prepare import ROOT, exchange, save

EVIDENCE = Path('analysis/reimplementation/scan-config/strip-capture-execution')
ENTRY_SOURCES = (
    'tools/scan_reconnect_probe.py',
    'tools/scan_recover_reconnect.py',
    'tools/scan_strip_launcher.py',
    'tools/scan_strip_provision.py',
    'tools/scan_strip_reconnect.py',
    'tools/scan_strip_reconnect_probe.py',
    'tools/scan_strip_recovery.py',
    'tools/scan_strip_recovery_evidence.py',
    'tools/scan_strip_recovery_launcher.py',
    'tools/scan_strip_registry.py',
    'tools/scan_strip_restore.py',
    'tools/scan_strip_root.py',
)
MAX_PAYLOAD = 1_000_000
MAX_REPLY = 65536


def module_name(filename):
    name = filename.removesuffix('.py').replace('/', '.')
    return name.removesuffix('.__init__')


ROOT_FILES = tuple(sorted(set(ENTRY_SOURCES + package.SOURCES +
                              tuple(name.replace('.', '/') + '.py' for name in client.MODULES))))
ROOT_MODULES = ('tools', *map(module_name, ROOT_FILES))

LOADER = '''
import base64
import hashlib
import importlib.abc
import importlib.util
import json
import sys

def require(condition, message):
    if not condition:
        raise ValueError(message)

require(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and sys.flags.optimize == 0,
        'Isolated sealed Python required')
payload = sys.stdin.buffer.read(SIZE + 1)
require(len(payload) == SIZE and hashlib.sha256(payload).hexdigest() == DIGEST, 'Pinned root source payload')
rows = json.loads(payload)
require(tuple(row[0] for row in rows) == MODULES, 'Fixed root module inventory')
sources = {name: base64.b64decode(raw, validate=True) for name, raw in rows}
require(not set(MODULES).intersection(sys.modules), 'Root module imported before sealed loader')

class SealedSources(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in sources:
            return importlib.util.spec_from_loader(fullname, self, is_package=fullname in ('tools', 'driver_reimplementation'))
        if fullname.startswith(('tools.', 'driver_reimplementation.')):
            raise ModuleNotFoundError('Module outside the sealed inventory: ' + fullname)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        name = module.__name__
        module.__file__ = '<sealed:' + name + '>'
        if hasattr(module, '__path__'):
            module.__path__ = []
        raw = sources[name]
        module.__sealed_source__ = raw
        module.__sealed_sha256__ = hashlib.sha256(raw).hexdigest()
        exec(compile(raw, module.__file__, 'exec'), module.__dict__)

sys.meta_path.insert(0, SealedSources())
from tools import scan_strip_root
if CHILD_PIN is not None:
    if DIRECTORY is None:
        scan_strip_root.require_root_runtime()
        from tools import scan_strip_recovery
        result = scan_strip_recovery.check(PACKAGE_PIN, CHILD_PIN)
        status = 0
    else:
        from tools import scan_strip_restore
        result = scan_strip_restore.run(DIRECTORY, PACKAGE_PIN, CHILD_PIN)
        status = 0 if result['result'] == 'strip-reconnect-restored' else 2
elif SOURCE_KIND is None:
    for name in MODULES:
        __import__(name)
    result = scan_strip_root.review(DIRECTORY, PACKAGE_PIN, provision_state=PROVISION_STATE)
    status = 0
else:
    result = scan_strip_root.run(DIRECTORY, PACKAGE_PIN, SOURCE_KIND, prepared_connection=PREPARED_CONNECTION,
                                 previous=PREVIOUS)
    status = scan_strip_root.exit_status(result)
print(json.dumps(dict(root_payload_sha256=DIGEST, package_sha256=PACKAGE_PIN, result=result),
                 sort_keys=True, separators=(',', ':'), ensure_ascii=True), flush=True)
raise SystemExit(status)
'''

REMOTE = '''
import base64
import json
import os
import subprocess
import sys
import tempfile

if (os.getuid(), os.geteuid(), os.getgid(), os.getegid(), os.getcwd()) != (1000, 1000, 1000, 1000, '/'):
    raise ValueError('Fixed ordinary Pi invocation required')
if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and sys.flags.optimize == 0):
    raise ValueError('Isolated ordinary Pi process required')
payload = base64.b64decode(PAYLOAD, validate=True)
with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
    child = subprocess.Popen(('/usr/bin/sudo', '-n', '--', '/usr/bin/env', '-i',
                              *(key + '=' + value for key, value in ENV.items()),
                              '/usr/bin/python3.11', '-I', '-S', '-B', '-c', PROGRAM),
                             stdin=subprocess.PIPE, stdout=out, stderr=err, close_fds=True, cwd='/', env=ENV)
    try:
        child.communicate(payload)
    finally:
        if child.returncode is None:
            child.wait()
    root_stdout = os.pread(out.fileno(), MAX_REPLY + 1, 0)
    root_stderr = os.pread(err.fileno(), MAX_REPLY + 1, 0)
    if len(root_stdout) > MAX_REPLY or len(root_stderr) > MAX_REPLY:
        raise ValueError('Root result exceeds the reply bound')
    result = dict(stage='strip-root-returned', root_wait=child.returncode,
                  root_stdout=root_stdout.decode('ascii'), root_stderr=root_stderr.decode('ascii', 'replace'))
    print(json.dumps(result, ensure_ascii=True, separators=(',', ':'), sort_keys=True), flush=True)
    raise SystemExit(child.returncode if 0 <= child.returncode <= 255 and child.returncode else
                     bool(root_stderr) if child.returncode == 0 else 2)
'''


def root_payload():
    sources = [('tools', '')]
    for filename in ROOT_FILES:
        data = (ROOT / filename).read_bytes()
        package.need(0 < len(data) <= package.MAX_FILE_BYTES, 'Bounded sealed strip module')
        sources.append((module_name(filename), base64.b64encode(data).decode('ascii')))
    raw = package.encoded(sources)
    package.need(len(raw) <= MAX_PAYLOAD and len(set(ROOT_MODULES)) == len(ROOT_MODULES), 'Bounded sealed strip root payload')
    return raw


def pinned_program(payload, **request):
    package.need(type(payload) is bytes and 0 < len(payload) <= MAX_PAYLOAD, 'Bounded sealed strip root payload')
    pins = dict(SIZE=len(payload), DIGEST=package.digest(payload), MODULES=ROOT_MODULES, **request)
    program = ''.join(f'{name}={value!r}\n' for name, value in pins.items()) + LOADER
    ast.parse(program, feature_version=(3, 11))
    package.need(len(program.encode()) < 16384, 'Bounded root bootstrap argument')
    return program


def root_program(ready, payload, source_kind, *, provision_state=False, child_pin=None):
    package.need(source_kind in (None, 'non-sensitive', 'empty') and type(provision_state) is bool and
                 (not provision_state or source_kind is None) and
                 (child_pin is None or (package.sha256_pin(child_pin) and not provision_state and source_kind is None)),
                 'Exactly one root strip action')
    path = Path(ready['directory'])
    package.need(path.parent == package.PACKAGE_PARENT and
                 path.name == 'scan-strip-package-' + ready['plan']['output_name'].removeprefix('scan-strip-run-') and
                 package.sha256_pin(ready['package_sha256']), 'Independently reviewed package reference')
    previous = None
    connection = ready.get('connection')
    if connection is not None:
        previous = (ready['previous_directory'], ready['previous_package_sha256'])
    return pinned_program(payload, DIRECTORY=str(path), PACKAGE_PIN=ready['package_sha256'], SOURCE_KIND=source_kind,
                          PROVISION_STATE=provision_state, CHILD_PIN=child_pin, PREPARED_CONNECTION=connection,
                          PREVIOUS=previous)


def prepare_remote(ready, payload, source_kind, *, provision_state=False, child_pin=None):
    return wrap_remote(root_program(ready, payload, source_kind, provision_state=provision_state, child_pin=child_pin), payload)


def wrap_remote(program, payload):
    settings = dict(PROGRAM=program, PAYLOAD=base64.b64encode(payload).decode('ascii'), ENV=client.ENV, MAX_REPLY=MAX_REPLY)
    return (''.join(f'{name}={value!r}\n' for name, value in settings.items()) + REMOTE).encode('ascii')


def verify_result(work, ssh_wait, ready, payload, source_kind, *, provision_state=False, child_pin=None, restore=False):
    receipt = json.loads((work / 'ssh-result.json').read_bytes())
    with (work / 'ssh.stdout').open('rb') as stream:
        outer = stream.read(4 * MAX_REPLY + 1)
    package.need((work / 'ssh.stderr').stat().st_size == 0 and 0 < len(outer) <= 4 * MAX_REPLY and
                 receipt['ssh_wait'] == ssh_wait and receipt['ssh.stdout'] ==
                 dict(bytes=len(outer), sha256=package.digest(outer)), 'Owned strip SSH result')
    row = json.loads(outer)
    package.need(package.encoded(row) == outer and set(row) == {'stage', 'root_wait', 'root_stdout', 'root_stderr'} and
                 row['stage'] == 'strip-root-returned' and type(row['root_wait']) is int and
                 row['root_wait'] == ssh_wait and not row['root_stderr'], 'Owned sealed root result')
    report = json.loads(row['root_stdout'])
    package.need(package.encoded(report).decode('ascii') == row['root_stdout'] and
                 set(report) == {'root_payload_sha256', 'package_sha256', 'result'} and
                 report['root_payload_sha256'] == package.digest(payload) and
                 report['package_sha256'] == ready['package_sha256'], 'Sealed root result pins')
    result = report['result']
    if restore:
        outcome = result.get('result')
        expected = ((0, 'strip-reconnect-restored', True, True), (2, 'strip-reconnect-stopped', False, False),
                    (2, 'strip-reconnect-stopped', False, None), (2, 'strip-reconnect-stopped', False, True))
        package.need(result.get('package_sha256') == ready['package_sha256'] and result.get('child_sha256') == child_pin and
                     type(result['services_restored']) is bool and
                     (result['lease_cleared'] is None or type(result['lease_cleared']) is bool) and
                     (ssh_wait, outcome, result['services_restored'], result['lease_cleared']) in expected,
                     'Verified strip recovery result and wait')
    elif child_pin is not None:
        package.need(ssh_wait == 0 and result.get('package_sha256') == ready['package_sha256'] and
                     result.get('child_sha256') == child_pin and result.get('restoration_authorized') is False,
                     'Verified read-only strip reconnect result')
    elif source_kind is None:
        from tools.scan_strip_provision import ANCHOR, LEAVES

        state = result['root_state']
        expected = dict(result='strip-package-verified', package_sha256=ready['package_sha256'], plan=ready['plan'])
        status = ('existing', 'created') if provision_state else ('existing', 'missing')
        package.need(ssh_wait == 0 and result == dict(expected, root_state=state) and
                     set(state) == {'anchor', 'ready', 'directories'} and state['anchor'] == str(ANCHOR) and
                     set(state['directories']) == set(LEAVES) and all(item in status for item in state['directories'].values()) and
                     state['ready'] is ('missing' not in state['directories'].values()), 'Verified root review result')
    else:
        from tools.scan_strip_root import exit_status
        package.need(result.get('source_kind_declared') == source_kind and exit_status(result) == ssh_wait,
                     'Root result, source declaration and wait disagree')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify-only', action='store_true', help='verify staged bytes using the sealed Pi entry')
    mode.add_argument('--provision-state', action='store_true', help='verify the package and create missing root state directories')
    mode.add_argument('--execute', choices=('non-sensitive', 'empty'), metavar='SOURCE_KIND')
    mode.add_argument('--check-reconnect', nargs=2, metavar=('PACKAGE_SHA256', 'CHILD_SHA256'),
                      help='check retained strip recovery evidence without probing USB or clearing the lease')
    mode.add_argument('--restore-reconnect', metavar='CHILD_SHA256',
                      help='verify a new connection, probe GET6 and restore the stopped strip window')
    args = parser.parse_args(argv)
    os.umask(0o077)
    payload = root_payload()
    child_pin = None
    if args.check_reconnect:
        package_pin, child_pin = args.check_reconnect
        if args.prepared or not all(map(package.sha256_pin, (package_pin, child_pin))):
            parser.error('Reconnect check takes the two recorded SHA-256 pins and no preparation directory')
        ready = dict(package_sha256=package_pin)
        program = wrap_remote(pinned_program(payload, PACKAGE_PIN=package_pin, CHILD_PIN=child_pin, DIRECTORY=None), payload)
        scope = 'read stopped strip window, retained lease and current kernel reconnect evidence; no USB probe or service action'
    else:
        if args.prepared is None:
            parser.error('Package review, provisioning and execution require --prepared')
        child_pin = args.restore_reconnect
        if child_pin is not None and not package.sha256_pin(child_pin):
            parser.error('Reconnect restoration requires the recorded child SHA-256')
        evidence = args.prepared.resolve(strict=True)
        if evidence.parent == ROOT / readdress.PREPARATION:
            ready = readdress.review_readdressed(evidence)
        else:
            ready = prepare.review_prepared(evidence)
        program = prepare_remote(ready, payload, args.execute, provision_state=args.provision_state, child_pin=child_pin)
        scope = ('review strip package using sealed root sources; no lease, service or USB action' if args.verify_only else
                 'one prepared non-sensitive 1200dpi flatbed strip in fixed maintenance window; retain unresolved ownership')
        if args.provision_state:
            scope = 'verify strip package and provision fixed private root directories; no lease, service or USB action'
        if child_pin is not None:
            scope = 'one GET6 after verified strip reconnect; clear the proven lease and restore original idle services'
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3)
    work = ROOT / EVIDENCE / stamp
    work.mkdir(mode=0o700, parents=True, exist_ok=False)
    save(work, 'prepared-reference.json', dict(preparation=str(args.prepared.resolve()) if args.prepared else None,
         ready=ready, child_sha256=child_pin, restore_reconnect=args.restore_reconnect is not None,
         source_kind=args.execute, provision_state=args.provision_state, root_payload_sha256=package.digest(payload),
         source_count=len(ROOT_MODULES)))
    status = exchange(work, program, scope=scope)
    result = verify_result(work, status, ready, payload, args.execute, provision_state=args.provision_state, child_pin=child_pin,
                           restore=args.restore_reconnect is not None)
    save(work, 'reviewed-result.json', result)
    print(json.dumps(result, sort_keys=True), flush=True)
    return status


if __name__ == '__main__':
    raise SystemExit(main())
