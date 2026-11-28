#!/usr/bin/env python3
"""Build and statically audit local FAKE-linked native PRINT tests, then run them.
No Pi, real libusb, deployment, services, documents, downloads or production run.
"""
import ast
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import resource
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BASE = 'analysis/reimplementation/print-usb/transaction-core/20261113-193357-675256/validation.json'
BASE_SHA = 'b469ea759184e12fc467ccbe6a47a8e14909006c63d5421a231f855f20dcb075'
PREPARATION = 'analysis/reimplementation/print-usb/native-audit/20261113-202111-504574'
CHANGED = ('driver_reimplementation/native/print_usb_linux.c',
           'driver_reimplementation/native/print_usb_linux.h',
           'driver_reimplementation/native/print_usb_main.c',
           'test_print_usb_linux.py', 'tools/inspect_print_usb.py')
NEW = ('driver_reimplementation/native/print_sha256.h', 'test_print_usb_audit.c',
       'test_print_usb_audit.py', 'tools/validate_print_native_audit.py')
FIXTURE = 'analysis/reimplementation/print-input/runs/20261109-170518-288152/full-synthetic/offline-only.job'
FIXTURE_SHA = '30fa9475c3911332069d6b6c20bfc509ee0523aead2da8b6ead5347131561b47'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open('xb') as stream:
        stream.write(data)


def limits():
    os.umask(0o077)  # Private compiler artifacts; test runners opt into 0022 below.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def main():
    os.umask(0o077)
    assert platform.system() == 'Darwin', 'This validator audits local Mach-O fake binaries only'
    assert digest(ROOT / BASE) == BASE_SHA
    prior = json.loads((ROOT / BASE).read_text())
    old = {**prior['protected_hashes'], **prior['source_hashes'], BASE: BASE_SHA}
    before = json.loads((ROOT / PREPARATION / 'before.json').read_text())
    assert set(before) == set(CHANGED)
    protected = {name: value for name, value in old.items() if name not in CHANGED}
    for name in CHANGED:
        assert old[name] == before[name]
        protected[PREPARATION + '/before/' + name] = before[name]
    for name, expected in protected.items():
        assert digest(ROOT / name) == expected, name
    assert digest(ROOT / FIXTURE) == FIXTURE_SHA
    sources = {name: digest(ROOT / name) for name in CHANGED + NEW}
    assert all(str(p.relative_to(ROOT)) in protected or str(p.relative_to(ROOT)) in sources
               for p in ROOT.glob('test_*.py')), 'Unreviewed test discovery input'
    work = ROOT / 'analysis/reimplementation/print-usb/native-audit' / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work.mkdir(parents=True, mode=0o700)
    for name in sources:
        if name.endswith('.py'): ast.parse((ROOT / name).read_text(), feature_version=(3, 11))
        save(work / 'source-snapshot' / name, (ROOT / name).read_bytes())
    from inspect_print_usb import inspect, ALLOWED
    static = inspect()
    save(work / 'static-api-evidence.json', (json.dumps(static, indent=2) + '\n').encode())
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(('M1136_', 'DYLD_', 'LD_')) and k not in ('PYTHONHOME', 'PYTHONPATH')}
    env.update(PYTHONDONTWRITEBYTECODE='1', ASAN_OPTIONS='halt_on_error=1:symbolize=0',
               UBSAN_OPTIONS='halt_on_error=1:symbolize=0')
    commands, audited = [], {}
    host_tools = {sys.executable, '/usr/bin/clang', '/usr/bin/nm', '/usr/bin/otool', '/bin/sh'}
    def run(command, label, cwd=ROOT, environment=env, ok=True):
        command = list(map(str, command))
        assert command[0] in host_tools or command[0] in audited, ('Unaudited executable', command[0])
        if command[0] in audited: assert digest(Path(command[0])) == audited[command[0]]['sha256']
        entry = {'command': command, 'cwd': str(cwd), 'state': 'starting'}
        save(work / (label + '.invocation.json'), (json.dumps(entry, indent=2) + '\n').encode())
        p = subprocess.run(command, cwd=cwd, env=environment, capture_output=True,
                           timeout=240, preexec_fn=limits)
        entry.update(state='returned', exit=p.returncode)
        commands.append(entry)
        save(work / (label + '.stdout'), p.stdout)
        save(work / (label + '.stderr'), p.stderr)
        save(work / (label + '.result.json'), (json.dumps(entry, indent=2) + '\n').encode())
        if ok: assert p.returncode == 0, ('Preserved failure, no automatic retry', work, label)
        return p
    compiler = run(['/usr/bin/clang', '--version'], 'compiler').stdout.decode()
    include = ROOT / 'analysis/reference-source/libusb-1.0.26/libusb'
    native = ROOT / 'driver_reimplementation/native'
    base = ['/usr/bin/clang', '-std=c11', '-D_POSIX_C_SOURCE=200809L', '-Wall', '-Wextra', '-Werror',
            '-I'+str(include), '-I'+str(native), '-I'+str(ROOT/'tools')]
    backend, fake = native/'print_usb_linux.c', ROOT/'tools/print_usb_fake.c'
    def audit(binary, label, sanitizer=False):
        symbols = run(['/usr/bin/nm', '-g', binary], label+'-symbols').stdout.decode()
        unresolved = run(['/usr/bin/nm', '-u', binary], label+'-undefined').stdout.decode()
        dynamic = run(['/usr/bin/otool', '-L', binary], label+'-dependencies').stdout.decode()
        strong = set(re.findall(r'^\S+\s+T\s+_(libusb_\w+)$', symbols, re.M))
        assert strong == ALLOWED and re.search(r'^\S+\s+T\s+_pu_test_clock$', symbols, re.M)
        assert not re.search(r'_libusb_\w+|_(?:dlopen|dlsym|ioctl|system|execve|posix_spawn)\b', unresolved)
        libraries = re.findall(r'^\s+(\S+) \(compatibility version', dynamic, re.M)
        allowed = {'/usr/lib/libSystem.B.dylib'}
        if sanitizer: allowed.add('@rpath/libclang_rt.asan_osx_dynamic.dylib')
        assert set(libraries) == allowed, libraries
        audited[str(binary)] = {'sha256': digest(binary), 'strong_fake_libusb': len(strong),
                                'libraries': libraries, 'sanitizer': sanitizer}
    programs = {}
    for mode, flags in (('normal', ['-O2']), ('sanitized', ['-O1', '-g', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])):
        binary = work / ('audit-' + mode)
        run(base + ['-DPU_OFFLINE_TEST', *flags, backend, fake, ROOT/'test_print_usb_audit.c', '-o', binary], 'compile-audit-'+mode)
        audit(binary, 'audit-'+mode, mode=='sanitized')
        programs[mode] = binary
    for name, definitions, source in (
        ('required', ['-DPU_OFFLINE_TEST', '-DPU_REQUIRE_AUDIT'], ROOT/'test_print_usb_audit.c'),
        ('legacy', ['-DPU_OFFLINE_TEST'], ROOT/'test_print_usb_linux.c'),
        ('cli', ['-DPU_OFFLINE_TEST'], native/'print_usb_main.c'),
        ('platform-guard', [], native/'print_usb_main.c')):
        binary = work / name
        run(base + [*definitions, '-O2', backend, fake, source, '-o', binary], 'compile-'+name)
        audit(binary, name)
        programs[name] = binary
    # Reuse the unchanged 64-case regression matrix, with only its CALL site
    # redirected at compilation to checked API + an in-memory TEST callback.
    bridge = work / 'checked-bridge.c'
    save(bridge, b'''/* TEST ONLY: not a durable sink or production approval source. */
#include "print_usb_linux.h"
#include "print_sha256.h"
static int receipt(void *u, const struct pu_event *e, const struct pu_report *r) {
    (void)u; (void)e; (void)r; return 0;
}
int pu_legacy_matrix_checked(const struct pu_target *t, const unsigned char *data,
    size_t n, volatile sig_atomic_t *stop, struct pu_report *r) {
    struct pu_audit a = {.record=receipt};
    if (data && n && n <= PU_MAX_JOB && pu_job_sha256(data,n,a.expected_job_sha256)) return PU_ARGUMENT;
    return pu_send_checked(t,data,n,stop,&a,r);
}
''')
    matrix_obj = work/'checked-matrix.o'
    run(base + ['-DPU_OFFLINE_TEST', '-Dpu_send=pu_legacy_matrix_checked', '-O2', '-c', ROOT/'test_print_usb_linux.c', '-o', matrix_obj], 'compile-checked-matrix')
    for mode, flags in (('normal', ['-O2']), ('sanitized', ['-O1', '-g', '-fsanitize=address,undefined', '-fno-omit-frame-pointer'])):
        binary = work / ('legacy-checked-'+mode)
        run(base + ['-DPU_OFFLINE_TEST', *flags, backend, fake, bridge, matrix_obj, '-o', binary], 'compile-legacy-checked-'+mode)
        audit(binary, 'legacy-checked-'+mode, mode=='sanitized')
        programs['checked-'+mode] = binary
    # Freestanding SHA syntax/width check ONLY: not Linux sysroot/Pi ABI proof.
    probe = work/'arm-sha-probe.c'
    save(probe, b'''#include "print_sha256.h"
_Static_assert(sizeof(void *)==4 && sizeof(size_t)==4, "ARM32 required");
_Static_assert(sizeof(uint32_t)==4 && sizeof(uint64_t)==8, "fixed width");
int probe(const unsigned char *p, size_t n, unsigned char *out) { return pu_job_sha256(p,n,out); }
''')
    run(['/usr/bin/clang', '-target', 'armv6-none-eabi', '-ffreestanding', '-std=c11', '-Wall', '-Wextra', '-Werror',
         '-I'+str(native), '-fsyntax-only', probe], 'arm-sha-syntax')
    run(['/bin/sh', '-n', ROOT/'tools/build_print_usb.sh'], 'builder-syntax')
    refused = run([sys.executable, '-B', ROOT/'tools/prepare_print_pi_bundle.py', work/'old-bundle-must-not-create'], 'old-bundle-refusal', ok=False)
    assert refused.returncode != 0 and b'Previously validated source changed' in refused.stderr
    assert not (work/'old-bundle-must-not-create').exists()
    native_results = {}
    for mode in ('normal', 'sanitized'):
        value = json.loads(run([programs[mode]], 'matrix-'+mode).stdout)
        assert value == dict(native_audit_cases=170, boundaries=42, fake_usb=True, live_resources=0)
        native_results[mode] = value
    for name in ('legacy', 'checked-normal', 'checked-sanitized'):
        value = json.loads(run([programs[name], ROOT/FIXTURE], 'matrix-'+name).stdout)
        assert value == dict(native_cases=64, fixture_bytes_compared=56455, live_resources=0, fake_usb=True)
        native_results[name] = value
    assert json.loads(run([programs['required'], '--legacy-guard'], 'required-guard').stdout)['legacy_rejected']
    hashes = []
    for size in (0, 55, 56, 63, 64, 65, 1000000, 16*1024*1024):
        data = (bytes(range(256))*((size+255)//256))[:size]
        path = work/'hash-inputs'/str(size)
        save(path, data)
        expected = hashlib.sha256(data).hexdigest()
        actual = run([programs['sanitized'], '--hash', path], 'sanitized-hash-'+str(size)).stdout.decode().strip()
        assert actual == expected
        hashes.append({'bytes': size, 'sha256': actual})
    examples = {}
    for mode in ('complete', 'fail-return'):
        directory = work / ('native-sink-'+mode); directory.mkdir(mode=0o700)
        facts = json.loads(run([programs['sanitized'], '--journal', mode, directory, ROOT/FIXTURE], 'sink-'+mode).stdout)
        assert facts['digest'] == FIXTURE_SHA and facts['confirmed_bytes'] == 56455
        assert facts['test_sink_only'] and facts['fake_usb'] and not facts['device_print_verified']
        assert facts['result'] == ('ok' if mode=='complete' else 'audit')
        assert facts['release_returned'] and facts['close_returned'] and facts['exit_returned']
        examples[mode] = facts
    # Existing sanitizers' intentional fault binaries: expected failures only.
    old_usb = json.loads((ROOT/'analysis/reimplementation/print-usb/pi-build/20261112-172452-b2e84d/local-fix/full-regression/validation.json').read_text())
    controls = {}
    for name, entry in old_usb['sanitizer_controls'].items():
        path = ROOT/entry['path']; assert digest(path) == entry['sha256']
        # Not a driver program. Explicitly allow this pinned historical fault
        # control, not a general exception for unaudited native executables.
        audited[str(path)] = {'sha256': entry['sha256'], 'purpose': 'historical intentional sanitizer fault'}
        p = run([path], 'positive-control-'+name, ok=False)
        assert p.returncode != 0 and entry['diagnostic'].encode() in p.stderr
        controls[name] = {'path': entry['path'], 'exit': p.returncode, 'diagnostic': entry['diagnostic']}
    def stage(name):
        return ROOT/json.loads((ROOT/'analysis/reimplementation'/name/'validation.json').read_text())['run_directory']
    adaptive, old_native = stage('print-atmove'), stage('usbmon-offline')
    pyenv = dict(env)
    for key, name in (('M1136_NATIVE_MEMORY_LIB', 'libmemory-normal.dylib'), ('M1136_USB_SIM_LIB', 'libsim-normal.dylib')):
        path = old_native/name; assert digest(path) == protected[str(path.relative_to(ROOT))]; pyenv[key] = str(path)
    paths = {'M1136_MAPPED_TEST':stage('mapped-owner')/'mapped-normal',
             'M1136_JBIG_REFERENCE':adaptive/'repaired-core-reference',
             'M1136_PRINT_JOB_REFERENCE':adaptive/'at-reference-normal',
             'M1136_RENDER_REFERENCE':stage('print-render')/'render-reference-normal',
             'M1136_AT_REFERENCE':adaptive/'at-reference-normal',
             'M1136_PRINT_USB_TEST':programs['checked-normal'], 'M1136_PRINT_USB_CLI':programs['cli'],
             'M1136_PRINT_USB_GUARD':programs['platform-guard'], 'M1136_PRINT_AUDIT':programs['normal'],
             'M1136_PRINT_AUDIT_REQUIRED':programs['required']}
    for key, path in paths.items():
        value = digest(path)
        if str(path) not in audited: assert value == protected[str(path.relative_to(ROOT))]
        pyenv[key+'_BIN'], pyenv[key+'_SHA256'] = str(path), value
    runner = ('import os;os.umask(0o022);import unittest,json,sys; s=unittest.defaultTestLoader.%s; '
              'r=unittest.TextTestRunner(verbosity=2).run(s); '
              'print(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),skips=len(r.skipped)))); '
              'sys.exit(not r.wasSuccessful() or bool(r.skipped))')
    full = json.loads(run([sys.executable, '-B', '-c', runner % 'discover(".",pattern="test_*.py")'], 'python-all', environment=pyenv).stdout)
    assert full == dict(tests=1084, failures=0, errors=0, skips=0), full
    from driver_reimplementation.print_export import RUNTIME
    isolated = work/'isolated-package'
    for name in ['driver_reimplementation/'+n for n in RUNTIME]+['test_print_usb_audit.py']:
        save(isolated/name, (ROOT/name).read_bytes())
    code = f'import sys;sys.path.insert(0,{str(isolated)!r});'+runner % 'loadTestsFromName("test_print_usb_audit")'
    iso = json.loads(run([sys.executable, '-I', '-B', '-c', code], 'isolated', cwd=isolated, environment=pyenv).stdout)
    assert iso == dict(tests=8, failures=0, errors=0, skips=0), iso
    for name, expected in {**protected, **sources}.items(): assert digest(ROOT/name)==expected, name
    result = {'created':datetime.datetime.now().astimezone().isoformat(), 'run_directory':str(work.relative_to(ROOT)),
              'scope':'native buffer SHA and synchronous audit hooks, fake only; production sink/CLI not integrated',
              'python_tests':full, 'isolated_tests':iso, 'native_results':native_results,
              'sanitized_sha_comparisons':hashes, 'test_sink_examples':examples, 'sanitizer_controls':controls,
              'compiler':compiler, 'commands':commands, 'audited_binaries':audited,
              'source_hashes':sources, 'protected_hashes':protected, 'changed_from':before,
              'new_native_sanitizers':True, 'sanitizer_scope':'C checked core, SHA, fake and test sink; NOT real libusb/kernel/Python',
              'production_cli_unaudited_route_disabled':True, 'production_sink_integrated':False,
              'current_native_sources_pi_built':False, 'arm_check':'freestanding SHA syntax only',
              'pi_contacted':False, 'real_libusb_executed':False, 'service_changes':False,
              'private_documents_read':False, 'paper_output_verified':False,
              'artifact_hashes':{str(p.relative_to(work)):digest(p) for p in sorted(work.rglob('*')) if p.is_file()}}
    save(work/'validation.json',(json.dumps(result,indent=2)+'\n').encode())
    print(json.dumps({'run_directory':result['run_directory'],'python_tests':full,'native_results':native_results,
                      'production_sink_integrated':False,'pi_contacted':False},indent=2))


if __name__=='__main__':
    main()
