"""Fixed, compile-only Pi B1 recipe. Importing/running this module alone does nothing.

A separately approved stdin program may call build_once with a pinned flat source
bundle. No path selection, run-product step, ldd, shell, installer, device API,
service client or execution allowlist update. Requires cooperative OS/toolchain.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import stat
import struct
import subprocess
import sys

ROOT = Path('/home/jamie/m1136-driver-builds/gate-b1-20261118-133131')
HEADER = Path('/usr/include/libusb-1.0/libusb.h')
HEADER_SHA = 'ca94b99bf4ca9c588804eb0b2187f237a165d80b22054a27608abee3280b8eb0'
# From the qualified native gate revision, not hashes chosen by bundle contents.
PINS = {
    'print_fake_admission_main.c': '3103710605fda26412ab0eecef6ea80ee73e6fb211ff418381380e83ec569d01',
    'print_usb_transaction_main.c': '8603f6b7e9ec08f50b2a5576482a0ffe89428a9b910d9e66596c4a82c521c0a3',
    'print_usb_linux.c': '80be108920df95482f4f92496f2bb047a7d4a1fe5a63cefb6a978f92b8c88ea6',
    'print_usb_linux.h': 'c4ffa403e35a6182578ed92bd1d30709e71ced292027992fcb4897fc929dadab',
    'print_usb_journal.c': 'dfb338d01a8242bf48403450072a539c38b543f28349af7a7d7c3f15f6b5c344',
    'print_usb_journal.h': 'dde8a61845161111006f10c952e0de281469a8d1d5b25637fa46ccd53df2ca77',
    'print_sha256.h': 'c9038b9f066bf30588d640e096ed8114f2a5f121b842abaaeba5b14c1d2be2b4',
    'print_usb_fake.c': 'eb36c0e3d7747a3d02dd123d080cfcff3b624e0893de142c4fae46132e96c97d',
    'print_usb_fake.h': '41a0ace953748638e0f7895a6eb2ba84d68ad1edc2d2b4fd259333a298cfb9cf',
    'JBIG-GPL-2.0.txt': '91df39d1816bfb17a4dda2d3d2c83b1f6f2d38d53e53e41e8f97ad5ac46a0cad',
}
USB = set(('bulk_transfer claim_interface close control_transfer exit free_config_descriptor '
           'free_device_list get_active_config_descriptor get_bus_number get_configuration '
           'get_device_address get_device_descriptor get_device_list get_port_numbers get_version '
           'init kernel_driver_active open release_interface set_auto_detach_kernel_driver').split())
IMPORTS = set(('__assert_fail __gmon_start__ __libc_start_main abort calloc close fcntl fflush free fstat '
               'fstatat fsync geteuid getpid malloc memchr memcmp memcpy memset openat printf puts read '
               'sigaction sigemptyset snprintf strcmp strlen write').split())
PRODUCT = 'gate-arm.data'
SCHEMA = 'm1136-fake-gate-compile-only-v1'


def require(value, why):
    if not value:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')


def decode_bundle(data, expected):
    require(type(data) is bytes and 0 < len(data) <= 256*1024 and digest(data) == expected, 'Source bundle pin/size')
    fields = json.loads(data)
    require(type(fields) is dict and set(fields) == {'schema','files'} and fields['schema'] == SCHEMA, 'Bundle schema')
    require(type(fields['files']) is dict and set(fields['files']) == set(PINS), 'Fixed ordinary source leaves only')
    require(encode(fields) == data, 'Noncanonical/duplicate fields')
    files = {}
    for name, pin in PINS.items():
        raw = base64.b64decode(fields['files'][name], validate=True)
        require(digest(raw) == pin, 'Source hash mismatch: ' + name)
        files[name] = raw
    return files


def recipe():
    # No switches, compiler or extra inputs supplied by the caller. The old main
    # is included by the gated entry, NOT a separate translation unit.
    return (
        ('target', ('/usr/bin/cc','-dumpmachine')),
        ('version', ('/usr/bin/cc','-dumpfullversion')),
        ('compile', ('/usr/bin/cc','-std=c11','-D_POSIX_C_SOURCE=200809L','-DPU_OFFLINE_TEST',
                     '-march=armv6','-mfpu=vfp','-mfloat-abi=hard','-no-pie','-O2','-Wall','-Wextra','-Werror',
                     '-I/usr/include/libusb-1.0','-I.','print_usb_linux.c','print_usb_journal.c','print_usb_fake.c',
                     'print_fake_admission_main.c','-o',PRODUCT)),
        ('defined', ('/usr/bin/nm','-g','--defined-only',PRODUCT)),
        ('undefined', ('/usr/bin/nm','-u',PRODUCT)),
        ('header', ('/usr/bin/readelf','-hW',PRODUCT)),
        ('attributes', ('/usr/bin/readelf','-A',PRODUCT)),
        ('dynamic', ('/usr/bin/readelf','-dW',PRODUCT)),
        ('segments', ('/usr/bin/readelf','-lW',PRODUCT)),
    )


def audit(logs):
    # Narrow tool-output profile. Unknown compiler imports/declarations are a
    # refusal to accept, not cause to execute the ELF to discover what it does.
    defined = re.findall(r'^\S+\s+(\w)\s+(\S+)$', logs['defined'], re.M)
    usb = [(k,n[7:]) for k,n in defined if n.startswith('libusb_')]
    require(len(usb) == 20 and all(k=='T' for k,_ in usb) and {n for _,n in usb} == USB, 'Strong fake USB definitions')
    for n in ('main','pu_existing_fake_transaction_main','pu_send_checked','pu_test_clock','puj_create'):
        require(defined.count(('T',n)) == 1, 'Missing gated symbol: ' + n)
    imported = set()
    for line in logs['undefined'].splitlines():
        m = re.fullmatch(r'\s*([Uw]) ([A-Za-z_][A-Za-z_0-9]*)(?:@GLIBC_[0-9.]+)?',line)
        require(m is not None and m[2] in IMPORTS, 'Unknown import')
        imported.add(m[2])
    require({'getpid','read','write','close','sigaction','fsync','__libc_start_main'} <= imported,'Missing expected imports')
    require(all(tag in logs['header'] for tag in ('ELF32', 'little endian','Version5 EABI','hard-float ABI')) and
            re.search(r'Type:\s+EXEC\b',logs['header']) and re.search(r'Machine:\s+ARM$',logs['header'],re.M), 'ELF profile')
    require(re.search(r'Tag_CPU_arch:\s+v6$',logs['attributes'],re.M) and
            re.search(r'Tag_ABI_VFP_args:\s+VFP registers$',logs['attributes'],re.M),'ARMv6 hard float')
    require(re.findall(r'\(NEEDED\).*?\[([^]]+)\]',logs['dynamic']) == ['libc.so.6'] and
            not re.search(r'\((RPATH|RUNPATH|FILTER|AUXILIARY|AUDIT|DEPAUDIT|TEXTREL)\)',logs['dynamic']), 'Dynamic profile')
    require(re.findall(r'\[Requesting program interpreter: ([^]]+)\]',logs['segments']) == ['/lib/ld-linux-armhf.so.3'], 'Interpreter')
    return dict(strong_fake_usb=20, imports=sorted(imported), execution_authorized=False, loaded_dependencies_attested=False)


def stable_read(path, maximum):
    def ident(s):
        return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and before.st_size<=maximum,'Bounded ordinary file')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        require(ident(os.fstat(fd))==ident(before),'Open changed')
        with os.fdopen(fd,'rb',closefd=False) as f:
            data=f.read(maximum+1)
        require(len(data)==before.st_size and ident(os.fstat(fd))==ident(before)==ident(path.lstat()),'Read changed')
        return data
    finally:
        os.close(fd)


def write_new(path, data):
    with path.open('xb') as f:
        f.write(data);f.flush();os.fsync(f.fileno())


def build_once(data, expected):
    """Called only by the fixed generated stdin program AFTER separate permission."""
    u=os.uname()
    require((u.sysname,u.nodename,u.machine,u.release,os.geteuid(),struct.calcsize('P')) ==
            ('Linux','printpi','armv6l','6.12.109+rpt-rpi-v6',1000,4), 'Only separately approved Pi build')
    require(sys.version_info[:3]==(3,11,2) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode, 'Isolated system Python')
    files=decode_bundle(data,expected)
    require(ROOT.parent.resolve(strict=True)==ROOT.parent,'Canonical build parent')
    for path in (ROOT.parent,ROOT.parent.parent):
        s=path.lstat();require(stat.S_ISDIR(s.st_mode) and s.st_uid==1000 and stat.S_IMODE(s.st_mode)==0o700,'Private build root')
    require(digest(stable_read(HEADER,512*1024))==HEADER_SHA,'System header differs')
    os.umask(0o077);resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    ROOT.mkdir(mode=0o700)  # permanent, exclusive for every invocation; never recreate after a failure
    write_new(ROOT/'sources.json',data)
    for name,raw in files.items():write_new(ROOT/name,raw)
    require(all(stable_read(ROOT/n,128*1024)==b for n,b in files.items()),'Source write/readback')
    env=dict(PATH='/usr/bin:/bin',LANG='C',LC_ALL='C',TZ='UTC',TMPDIR=str(ROOT))
    logs={};image=None
    for name,argv in recipe():
        if image is not None:require(stable_read(ROOT/PRODUCT,256*1024)==image,'Output changed during inspection')
        write_new(ROOT/(name+'.intent.json'),encode(list(argv)))
        with (ROOT/(name+'.stdout')).open('xb') as out,(ROOT/(name+'.stderr')).open('xb') as err:
            child=subprocess.Popen(argv,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,close_fds=True)
            rc=child.wait()  # retain and wait before emitting/logging the return; no retry/kill
        write_new(ROOT/(name+'.exit'),encode(rc))
        stdout=stable_read(ROOT/(name+'.stdout'),65536);stderr=stable_read(ROOT/(name+'.stderr'),65536)
        print(encode(dict(event='tool-return',name=name,argv=argv,rc=rc,stdout=base64.b64encode(stdout).decode(),
                          stderr=base64.b64encode(stderr).decode())).decode(),end='',flush=True)
        require(rc==0 and not stderr, 'Tool failed or produced diagnostics: '+name)
        logs[name]=stdout.decode('ascii')
        if name=='target':require(logs[name].strip()=='arm-linux-gnueabihf','Compiler target')
        if name=='version':require(logs[name].strip()=='12.2.0','Compiler version')
        if name=='compile':
            product=ROOT/PRODUCT;image=stable_read(product,256*1024)
            require(image.startswith(b'\x7fELF'),'Expected ELF data');product.chmod(0o400)
    require(all(stable_read(ROOT/n,128*1024)==b for n,b in files.items()) and
            digest(stable_read(HEADER,512*1024))==HEADER_SHA,'Source/header drift')
    facts=audit(logs);require(stable_read(ROOT/PRODUCT,256*1024)==image,'Final DATA changed')
    report=dict(event='compiled-data',root=str(ROOT),bundle_sha256=expected,bytes=len(image),sha256=digest(image),
                static_review=facts,product_invocations=0,production_enabled=False)
    write_new(ROOT/'result.json',encode(report))
    print(encode(dict(report,data=base64.b64encode(image).decode())).decode(),end='',flush=True)
