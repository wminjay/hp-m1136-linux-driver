#!/usr/bin/env python3
"""V2 BUILD-ONLY: verify by default; separately authorized ARMv6 fake tests only.

No upload, installation, service control or production execution. Hashes and
fake linking assume trusted OS/compiler/storage; not a hostile-host sandbox.
This is a test runner, NOT a production launcher or an authorization service.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import resource
import stat
import struct
import subprocess

SCHEMA = 'm1136-print-pi-build-only-v2'
FILES = frozenset({
    'driver_reimplementation/native/print_usb_linux.h',
    'driver_reimplementation/native/print_usb_linux.c',
    'driver_reimplementation/native/print_sha256.h',
    'driver_reimplementation/native/print_usb_journal.h',
    'driver_reimplementation/native/print_usb_journal.c',
    'driver_reimplementation/native/print_usb_transaction_main.c',
    'driver_reimplementation/licenses/JBIG-GPL-2.0.txt',
    'tools/print_usb_fake.h', 'tools/print_usb_fake.c',
    'tools/print_journal_faults.c', 'tools/build_print_usb.sh',
    'tools/print_pi_v2_build_check.py',
    'test_print_usb_audit.c', 'test_print_usb_journal.c',
    'fixtures/offline-synthetic.job', 'fixtures/manifest.json', 'BUILD-ONLY.md',
})
USB_SYMBOLS = frozenset(('get_version init exit get_device_list free_device_list get_bus_number '
    'get_device_address get_port_numbers get_device_descriptor get_active_config_descriptor '
    'free_config_descriptor open close set_auto_detach_kernel_driver kernel_driver_active '
    'claim_interface release_interface get_configuration control_transfer bulk_transfer').split())
USB_SYMBOLS = frozenset('libusb_'+s for s in USB_SYMBOLS)
HEADER = Path('/usr/include/libusb-1.0/libusb.h')
HEADER_SHA = 'ca94b99bf4ca9c588804eb0b2187f237a165d80b22054a27608abee3280b8eb0'
LIBRARY = Path('/usr/lib/arm-linux-gnueabihf/libusb-1.0.so.0.3.0')
LIBRARY_SHA = '3d8f27a2e7fcf3ea3ada5ddc18b89912490d704a43eb89b3ae2691a22a1059ba'
FIXTURE_SHA = '30fa9475c3911332069d6b6c20bfc509ee0523aead2da8b6ead5347131561b47'
FIXTURE_BYTES = 56455
MANIFEST_SHA = '2a715d9f3e850947e612180409abda7eed8ab1fe0a9a9e99ef2707f63f353c66'
BASELINE_SHA = '53fee8c6a3ec0f9553857668045b694bcf71c399ee042c6109b0a338f3f9e6a9'
TOOLS = frozenset(('/usr/bin/cc','/usr/bin/pkg-config','/usr/bin/nm','/usr/bin/readelf','/bin/sh'))
MAX_FILE = 2*1024*1024


def require(value, message):
    if not value: raise ValueError(message)


def pin(value):
    require(type(value) is str and re.fullmatch('[0-9a-f]{64}',value) is not None,'Invalid digest')
    return value


def strict_json(data):
    require(type(data) is bytes and 0 < len(data) <= 32768,'JSON bound')
    def pairs(items):
        result = {}
        for key,value in items:
            require(key not in result,'Duplicate JSON key');result[key]=value
        return result
    def reject(_): raise ValueError('Noninteger JSON number')
    try:
        result=json.loads(data.decode('utf-8'),object_pairs_hook=pairs,parse_float=reject,parse_constant=reject)
    except (UnicodeError,RecursionError) as exc: raise ValueError('Invalid JSON') from exc
    # Python versions differ in their JSON parser's recursion behavior. Bound
    # protocol depth explicitly, without recursive traversal or string counting.
    pending=[(result,0)]
    while pending:
        value,depth=pending.pop();require(depth<=16,'JSON nesting bound')
        if type(value) is dict: pending.extend((v,depth+1) for v in value.values())
        elif type(value) is list: pending.extend((v,depth+1) for v in value)
    return result


def identity(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def read_regular(path, *, private=False):
    before=path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and 0 < before.st_size <= MAX_FILE,'Bounded single regular file required')
    if private: require(before.st_uid==os.geteuid() and stat.S_IMODE(before.st_mode)==0o600,'Owned 0600 file required')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        require(identity(os.fstat(fd))==identity(before),'File changed on open')
        chunks=[];remaining=before.st_size+1
        while remaining:
            block=os.read(fd,min(65536,remaining))
            if not block: break
            chunks.append(block);remaining-=len(block)
        data=b''.join(chunks)
        require(len(data)==before.st_size and identity(os.fstat(fd))==identity(before) and identity(path.lstat())==identity(before),
                'File changed during read')
        return data
    finally: os.close(fd)  # No retry after uncertain close.


def digest(path): return hashlib.sha256(read_regular(path)).hexdigest()


def private_directory(path):
    s=path.lstat()
    require(stat.S_ISDIR(s.st_mode) and stat.S_IMODE(s.st_mode)==0o700 and s.st_uid==os.geteuid(),'Owned real 0700 directory required')


def verify_bundle(root, expected):
    pin(expected);private_directory(root)
    data=read_regular(root/'manifest.json',private=True)
    require(hashlib.sha256(data).hexdigest()==expected,'Manifest pin mismatch')
    m=strict_json(data)
    require(type(m) is dict and set(m)=={'schema','baseline_sha256','purpose','files'},'Unknown manifest fields')
    require(m['schema']==SCHEMA and m['baseline_sha256']==BASELINE_SHA and m['purpose']=='build-only-and-fake-tests',
            'Wrong build-only baseline/purpose')
    require(type(m['files']) is dict and set(m['files'])==FILES,'Exact file allowlist required')
    # Traverse ONLY expected directories; reject unexpected names without opening
    # or descending into them. Never glob the project or private document tree.
    tree={'.':set()}
    for name in FILES|{'manifest.json'}:
        parts=Path(name).parts
        for i,part in enumerate(parts):
            parent=str(Path(*parts[:i])) if i else '.'
            tree.setdefault(parent,set()).add(part)
    for relative,names in tree.items():
        directory=root/relative;private_directory(directory)
        require(set(os.listdir(directory))==names,'Unexpected/missing bundle entry')
    for name,meta in m['files'].items():
        require(type(meta) is dict and set(meta)=={'bytes','sha256'},'Unknown file metadata')
        require(type(meta['bytes']) is int and 0 < meta['bytes'] <= MAX_FILE,'Exact bounded file size required')
        pin(meta['sha256']);data=read_regular(root/name,private=True)
        require(len(data)==meta['bytes'] and hashlib.sha256(data).hexdigest()==meta['sha256'],'Source mismatch: '+name)
    require(digest(root/'fixtures/offline-synthetic.job')==FIXTURE_SHA and
            (root/'fixtures/offline-synthetic.job').stat().st_size==FIXTURE_BYTES and
            digest(root/'fixtures/manifest.json')==MANIFEST_SHA,'Not the fixed synthetic fixture')
    return m


def audit_symbols(defined, undefined, *, mac=False):
    def normalize(name):
        name=name.split('@')[0]
        return name[1:] if mac and name.startswith('_') else name
    symbols=[(kind,normalize(name)) for kind,name in re.findall(r'^\S+\s+([A-Za-z])\s+(\S+)\s*$',defined,re.M)]
    usb=[(kind,name) for kind,name in symbols if name.startswith('libusb_')]
    require(len(usb)==20 and {name for _,name in usb}==USB_SYMBOLS and all(kind=='T' for kind,_ in usb),'Exact strong fake USB symbols required')
    require(('T','pu_test_clock') in symbols,'Missing strong fake clock')
    imports=[normalize(line.split()[-1]) for line in undefined.splitlines() if line.strip()]
    require(not any(name.startswith('libusb_') for name in imports),'Unresolved USB import')
    forbidden=re.compile(r'^(?:dlopen|dlsym|ioctl|syscall|system|popen|fork|vfork|posix_spawn\w*|exec\w*)$')
    require(not any(forbidden.fullmatch(name) for name in imports),'Unexpected loader/device/process import')


def audit_elf(header, attributes, dynamic, *, production=False):
    require(re.search(r'Class:\s+ELF32\b',header) and re.search(r'Machine:\s+ARM\s*$',header,re.M), 'Expected ELF32 ARM')
    require('little endian' in header and 'hard-float ABI' in header,'Wrong ELF ABI')
    require(re.search(r'Tag_CPU_arch:\s+(?:v6|v6K|v6KZ)\s*$',attributes,re.M),'Expected ARMv6 attributes')
    require(not re.search(r'\((?:RPATH|RUNPATH)\)',dynamic),'Dynamic search path refused')
    libraries=re.findall(r'\(NEEDED\).*\[([^]]+)\]',dynamic)
    allowed={'libc.so.6','libgcc_s.so.1','ld-linux-armhf.so.3'}
    if production: allowed.add('libusb-1.0.so.0')
    require(libraries and set(libraries)<=allowed,'Unexpected dynamic dependency')
    require(('libusb-1.0.so.0' in libraries)==production,'Wrong fake/production link boundary')
    return libraries


def build_commands(root, output, header, *, compiler='/usr/bin/cc', arm=True):
    """Pure recipe data; Mac validation substitutes clang, never enables execute()."""
    native=root/'driver_reimplementation/native'
    flags=[compiler,'-std=c11','-D_POSIX_C_SOURCE=200809L','-DPU_OFFLINE_TEST','-O2','-Wall','-Wextra','-Werror',
           '-I'+str(header.parent),'-I'+str(native),'-I'+str(root/'tools')]
    if arm: flags+=['-march=armv6','-mfpu=vfp','-mfloat-abi=hard']
    core=[str(native/'print_usb_linux.c'),str(root/'tools/print_usb_fake.c')]
    journal=[str(native/'print_usb_journal.c')]
    mains={'audit-tests':([],[],root/'test_print_usb_audit.c'),
           'required-tests':(['-DPU_REQUIRE_AUDIT'],[],root/'test_print_usb_audit.c'),
           'journal-tests':([],journal,root/'test_print_usb_journal.c'),
           'fake-cli':([],journal,native/'print_usb_transaction_main.c'),
           'fault-cli':(['-DPUJ_TEST_IO'],journal+[str(root/'tools/print_journal_faults.c')],native/'print_usb_transaction_main.c')}
    return {name:flags+defs+core+extra+[str(main),'-o',str(output/name)] for name,(defs,extra,main) in mains.items()}


def permitted_command(command, audited):
    require(bool(command) and str(command[0]) in TOOLS|set(audited),'Command refused; production is never execution-allowlisted')
    if str(command[0]) in audited:
        require(digest(Path(command[0]))==audited[str(command[0])],'Audited fake executable changed')


def save_new(path, data):
    with path.open('xb') as f:
        f.write(data);f.flush();os.fsync(f.fileno())


def prepare_case(root, output, label):
    directory=output/label;directory.mkdir(mode=0o700)
    registry=directory/'registry';registry.mkdir(mode=0o700)
    bundle=directory/'bundle';bundle.mkdir(mode=0o700)
    s=registry.stat();plan=bytearray(280);plan[:8]=b'M1136P1\0';plan[8]=1
    struct.pack_into('>III',plan,12,FIXTURE_BYTES,100,1000)
    plan[24:28]=bytes((1,7,2,10));plan[28:30]=bytes((1,2));plan[36:46]=b'TEST-M1136'
    plan[168:200]=hashlib.sha256(('INDEPENDENT-OFFLINE-V2-'+label).encode()).digest()
    plan[200:232]=bytes.fromhex(MANIFEST_SHA);plan[232:264]=bytes.fromhex(FIXTURE_SHA)
    struct.pack_into('>QQ',plan,264,s.st_dev,s.st_ino)
    for name,data in (('plan.bin',bytes(plan)),('manifest.json',read_regular(root/'fixtures/manifest.json')),
                      ('offline-only.job',read_regular(root/'fixtures/offline-synthetic.job'))):
        save_new(bundle/name,data)
    return registry,bundle,bytes(plan)


def inspect_test_journal(data, plan):
    """Bounded test-fixture chain/readback, NOT a production trace verifier."""
    require(type(data) is bytes and len(data)<=MAX_FILE,'Journal bound')
    if len(data)<320:
        return {'header_valid':False,'records':0,'function_returned':False,'bytes':len(data),'safe_to_retry':False}
    require(data[:8]==b'M1136J1\0' and data[8:288]==plan,'Unexpected native header')
    chain=hashlib.sha256(data[:288]).digest();require(data[288:320]==chain,'Header checksum')
    offset=320;records=[];terminal=False
    while offset<len(data):
        require(not terminal and len(records)<2048 and len(data)-offset>=40,'Partial/excess/trailing native frame')
        seq,size,checksum=struct.unpack_from('>II32s',data,offset)
        require(seq==len(records) and 0<size<=2048 and offset+40+size<=len(data),'Native frame bounds')
        payload=data[offset+40:offset+40+size]
        require(hashlib.sha256(chain+data[offset:offset+8]+payload).digest()==checksum,'Native frame checksum')
        record=strict_json(payload)
        require(type(record) is dict and record.get('kind') in ('event','function-returned') and
                record.get('device_print_verified') is False,'Not a native test record')
        terminal=record['kind']=='function-returned';records.append(record)
        chain=checksum;offset+=40+size
    return {'header_valid':True,'records':len(records),'function_returned':terminal,'bytes':len(data),
            'final':records[-1] if records else None,'safe_to_retry':False}


def expect(data, expected):
    actual=strict_json(data)
    # JSON encoding distinguishes false from 0; Python dict equality does not.
    require(json.dumps(actual,sort_keys=True)==json.dumps(expected,sort_keys=True),'Unexpected test result')
    return actual


def smoke_tests(root, output, programs, run):
    """Shared local/ARM fake-only tests. run must audit/hash-check every program."""
    results={}
    results['audit']=expect(run([programs['audit-tests']],'run-audit-tests').stdout,
                           {'native_audit_cases':170,'boundaries':42,'fake_usb':True,'live_resources':0})
    results['required']=expect(run([programs['required-tests'],'--legacy-guard'],'run-required').stdout,
                              {'legacy_rejected':True,'fake_usb':True})
    registry,bundle,plan=prepare_case(root,output,'unit-fixture')
    results['journal']=expect(run([programs['journal-tests'],registry,bundle/'plan.bin'],'run-journal-tests').stdout,
                             {'journal_api_cases':309,'truncated_capsule_sizes':280,'fake_native_calls':0})
    require(b'production activation DISABLED' in run([programs['fake-cli'],'--help'],'fake-help').stdout,'Wrong CLI help')
    run([programs['fake-cli']],'fake-missing-guards',expected_rc=2)
    examples={}
    cases=(('complete',{}),('lost-bulk-return',{'FSYNC_AT':'55'}),('lost-final-checkpoint',{'FSYNC_AT':'79'}),
           ('startup-sync-failure',{'FSYNC_AT':'1'}),('partial-header',{'WRITE_AT':'1','WRITE_STYLE':'partial-error'}),
           ('uncertain-log-close',{'CLOSE_AT':'1'}))
    for label,fault in cases:
        registry,bundle,plan=prepare_case(root,output,'example-'+label)
        rfd=os.open(registry,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            bfd=os.open(bundle,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
            try:
                argv=[programs['fault-cli'],'--execute','--service-window-confirmed','--usb-lifecycle-ack',rfd,bfd,hashlib.sha256(plan).hexdigest()]
                result=run(argv,'example-'+label,expected_rc=3 if fault else 0,pass_fds=(rfd,bfd),faults=fault)
                facts=strict_json(result.stdout)
                require(facts['offline_test_build'] is True and facts['device_print_verified'] is False and
                        facts['safe_to_retry'] is False and type(facts['fake_live_resources']) is int and facts['fake_live_resources']==0,'Fake cleanup/receipt mismatch')
                started=label not in ('startup-sync-failure','partial-header')
                require(facts['transport_called'] is started and facts['fake_init_calls']==int(started),'Unexpected startup boundary')
                if started:
                    require(facts['confirmed_bytes']==FIXTURE_BYTES and facts['bulk_calls']==1 and
                            facts['release_returned']==facts['close_returned']==facts['exit_returned']==1,'Wrong native facts')
                journal=registry/(plan[168:200].hex()+'.pjt');raw=read_regular(journal,private=True)
                observed=inspect_test_journal(raw,plan)
                count={'complete':39,'lost-bulk-return':27,'lost-final-checkpoint':39,'startup-sync-failure':0,
                       'partial-header':0,'uncertain-log-close':39}[label]
                require(observed['records']==count and observed['function_returned']==(label in ('complete','lost-final-checkpoint','uncertain-log-close')),'Unexpected disk prefix')
                if label=='partial-header':require(len(raw)==7,'Wrong partial header effect')
                if label=='complete':
                    require(facts['journal_failed']==0 and facts['acknowledged_records']==39 and
                            observed['final']['candidate_result']==0 and observed['final']['confirmed_bytes']==FIXTURE_BYTES,'Wrong normal receipt')
                # Deliberate duplicate TEST of the same fake capsule. Not a
                # production retry, recovery or permission to reprint anything.
                duplicate=strict_json(run(argv,'duplicate-'+label,expected_rc=3,pass_fds=(rfd,bfd)).stdout)
                require(duplicate['transport_called'] is False and duplicate['fake_init_calls']==0 and
                        read_regular(journal,private=True)==raw,'Duplicate test modified/entered backend')
                examples[label]={'facts':facts,'journal':observed,'duplicate':duplicate,'journal_sha256':hashlib.sha256(raw).hexdigest()}
            finally: os.close(bfd)
        finally: os.close(rfd)
    results['examples']=examples
    return results


def execute(root, output, manifest_sha):
    verify_bundle(root,manifest_sha)
    require(platform.system()=='Linux' and platform.machine()=='armv6l' and struct.calcsize('P')==4,
            'Execution limited to separately approved Linux ARMv6/32-bit')
    root=root.resolve();output=output.absolute()
    require(not output.exists() and not output.is_symlink(),'New output directory required')
    require(root not in output.resolve().parents and output.resolve()!=root,'Output must be outside source bundle')
    require(digest(HEADER)==HEADER_SHA and digest(LIBRARY)==LIBRARY_SHA,'Reviewed installed libusb hashes required')
    os.umask(0o077);output.mkdir(mode=0o700);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    env={'PATH':'/usr/bin:/bin','HOME':str(output),'TMPDIR':str(output),'CC':'/usr/bin/cc','LANG':'C','LC_ALL':'C'}
    audited={}
    report={'schema':SCHEMA,'phase':'starting','manifest_sha256':manifest_sha,'commands':[],
            'kernel':platform.release(),'machine':platform.machine(),'python':platform.python_version(),
            'production_executed':False,'real_libusb_executed':False,'services_modified':False,
            'device_access':False,'permission_inferred_from_flags':False,'fake_audits':{}}
    def save_report():
        # Append immutable report snapshots, no overwrite of earlier failures.
        name='report-%04d.json'%len(list(output.glob('report-*.json')))
        save_new(output/name,(json.dumps(report,indent=2)+'\n').encode())
    def run(command,label,expected_rc=0,pass_fds=(),faults=None):
        command=list(map(str,command));permitted_command(command,audited)
        require(re.fullmatch('[a-z0-9-]+',label) is not None,'Internal label required')
        report['phase']=label;entry={'command':command,'label':label,'state':'starting','pass_fds':list(pass_fds)}
        report['commands'].append(entry);save_report()
        childenv=dict(env)
        require(not faults or command[0]==str(output/'fault-cli'),'Fault controls restricted to audited fault CLI')
        childenv.update({'M1136_TEST_'+k:v for k,v in (faults or {}).items()})
        try:
            result=subprocess.run(command,cwd=root,env=childenv,pass_fds=pass_fds,capture_output=True,timeout=180)
        except BaseException as exc:
            entry.update(state='exception',exception=type(exc).__name__)
            for suffix,data in (('stdout',getattr(exc,'stdout',None)),('stderr',getattr(exc,'stderr',None))):
                if data is not None:save_new(output/(label+'.'+suffix),data)
            save_report();raise
        save_new(output/(label+'.stdout'),result.stdout);save_new(output/(label+'.stderr'),result.stderr)
        entry.update(state='returned',exit=result.returncode);save_report()
        require(result.returncode==expected_rc,'Unexpected command exit; preserved, no automatic retry: '+label)
        return result
    try:
        report['compiler']=run(['/usr/bin/cc','--version'],'compiler').stdout.decode()
        report['compiler_target']=run(['/usr/bin/cc','-dumpmachine'],'compiler-target').stdout.decode().strip()
        require(report['compiler_target']=='arm-linux-gnueabihf','Unexpected compiler target')
        require(run(['/usr/bin/pkg-config','--modversion','libusb-1.0'],'libusb-version').stdout.strip()==b'1.0.26','Wrong libusb version')
        programs={}
        for name,command in build_commands(root,output,HEADER).items():
            run(command,'compile-'+name);binary=output/name;before=digest(binary)
            header=run(['/usr/bin/readelf','-h',binary],name+'-header').stdout.decode()
            attrs=run(['/usr/bin/readelf','-A',binary],name+'-attributes').stdout.decode()
            dynamic=run(['/usr/bin/readelf','-d',binary],name+'-dynamic').stdout.decode()
            libraries=audit_elf(header,attrs,dynamic)
            defined=run(['/usr/bin/nm','-g','--defined-only',binary],name+'-defined').stdout.decode()
            undefined=run(['/usr/bin/nm','-u',binary],name+'-undefined').stdout.decode()
            audit_symbols(defined,undefined)
            require(('puj_test_write' in defined)==(name=='fault-cli'),'Test I/O shim isolation mismatch')
            require(before==digest(binary),'Binary changed during audit')
            audited[str(binary)]=before;programs[name]=binary
            report['fake_audits'][name]={'sha256':before,'libraries':libraries,'strong_fake_usb':20}
        report['tests']=smoke_tests(root,output,programs,run)
        # The real-linked program is DATA only, never inserted into audited.
        run(['/bin/sh',root/'tools/build_print_usb.sh',output/'production-build-only'],'production-compile-only')
        production=output/'production-build-only/m1136-print-usb';before=digest(production)
        audit_elf(run(['/usr/bin/readelf','-h',production],'production-header').stdout.decode(),
                  run(['/usr/bin/readelf','-A',production],'production-attributes').stdout.decode(),
                  run(['/usr/bin/readelf','-d',production],'production-dynamic').stdout.decode(),production=True)
        defined=run(['/usr/bin/nm','-g','--defined-only',production],'production-defined').stdout.decode()
        undefined=run(['/usr/bin/nm','-u',production],'production-undefined').stdout.decode()
        require(not re.search(r'\b(?:libusb_\w+|pu_test_clock|pu_fake_\w+|puj_test_\w+)\b',defined),'Test symbols in production')
        require(set(re.findall(r'\b(libusb_\w+)\b',undefined))==USB_SYMBOLS,'Wrong production imports')
        require(b'production_policy_not_enabled' in read_regular(production),'Missing production refusal marker')
        require(before==digest(production),'Production data changed during audit')
        report['production_sha256']=before
        verify_bundle(root,manifest_sha)
        require(digest(HEADER)==HEADER_SHA and digest(LIBRARY)==LIBRARY_SHA,'Installed dependencies changed during build')
        report['phase']='build_and_fake_tests_passed';save_report()
        save_new(output/'report.json',(json.dumps(report,indent=2)+'\n').encode())
        return report
    except BaseException as exc:
        report.update(phase_at_error=report['phase'],phase='failed',error_category=type(exc).__name__)
        save_report();raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle',type=Path);parser.add_argument('--manifest-sha256',required=True)
    parser.add_argument('--execute',action='store_true');parser.add_argument('--output',type=Path)
    args=parser.parse_args();verify_bundle(args.bundle,args.manifest_sha256)
    if not args.execute:
        print(json.dumps({'mode':'verify-only','files_verified':len(FILES),'subprocesses_started':False,'device_access':False}))
        return
    if args.output is None:parser.error('--output required')
    print(json.dumps(execute(args.bundle,args.output,args.manifest_sha256),indent=2))


if __name__=='__main__':main()
