"""Ordinary-user source build and cache review; never executes the USB binary."""
import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess


def need(value,reason):
    if not value:raise ValueError(reason)


need(os.uname().nodename=='printpi' and os.uname().machine=='armv6l' and
     os.getuid()==os.geteuid()==1000 and struct.calcsize('P')==4,'fixed ordinary ARM32 builder')
base=Path('/home/jamie/m1136-driver-builds')
s=base.lstat();need(stat.S_ISDIR(s.st_mode) and s.st_uid==1000 and not s.st_mode&0o022,'build parent')
work=base/RUN_NAME;work.mkdir(mode=0o700,exist_ok=False)
pins={}
for name,encoded in FILES.items():
    need(name in ('scanner_usb_linux.c','scanner_usb_linux.h','test_scanner_usb_linux.c','scan_settings_probe.c',
        'driver_reimplementation/__init__.py','driver_reimplementation/loader.py','driver_reimplementation/scanner_settings.py',
        'driver_reimplementation/scanner_wire.py','driver_reimplementation/scanner_transport.py',
        'driver_reimplementation/scanner_session.py','driver_reimplementation/scanner_completion.py',
        'driver_reimplementation/scanner_linux.py','driver_reimplementation/scanner_bridge.py',
        'driver_reimplementation/scanner_capture.py','driver_reimplementation/scanner_capture_files.py',
        'driver_reimplementation/scanner_capture_profile.py','driver_reimplementation/scanner_capture_run.py',
        'driver_reimplementation/scanner_configure.py','driver_reimplementation/scanner_rows.py',
        'driver_reimplementation/scanner_transport_simulation.py','test_scanner_capture.py',
        'test_scanner_linux.py'),'source inventory')
    data=base64.b64decode(encoded,validate=True);pins[name]=hashlib.sha256(data).hexdigest()
    (work/name).parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (work/name).open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
    (work/name).chmod(0o400)
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O1','-g0','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard',
       '-fPIE','-pie','-Wl,-z,now','-I'+str(work),'-I/usr/include/libusb-1.0']
commands=[]
def run(label,args,allow_stderr=False):
    r=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,
        cwd='/',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
    commands.append(dict(label=label,args=args,returncode=r.returncode))
    need(r.returncode==0 and (allow_stderr or not r.stderr),'build/test failed: '+label+': '+r.stderr.decode('ascii','replace')[-2048:])
    return r.stdout
run('fake-compile',flags+['-DSU_OFFLINE_TEST',str(work/'scanner_usb_linux.c'),str(work/'test_scanner_usb_linux.c'),'-o',str(work/'fake')])
need(run('fake-test',[str(work/'fake')])==b'37 scanner USB lifecycle/count scenarios passed; fake USB only\n','fake test result')
run('native-compile',flags+[str(work/'scanner_usb_linux.c'),str(work/'scan_settings_probe.c'),'-lusb-1.0','-o',str(work/'scan-settings-query')])
binary=(work/'scan-settings-query').read_bytes()
need(binary[:6]==b'\x7fELF\x01\x01' and int.from_bytes(binary[18:20],'little')==40,'ARM32 ELF')
imports=run('native-imports',['/usr/bin/nm','-u',str(work/'scan-settings-query')]).decode('ascii')
need('libusb_bulk_transfer' in imports and 'libusb_claim_interface' in imports and
     'libusb_release_interface' in imports and 'hpmud' not in imports and 'bb_marvell' not in imports,'real libusb linkage')
(work/'scan-settings-query').chmod(0o500)
shared=[v for v in flags if v not in ('-fPIE','-pie')]+['-fPIC','-shared']
run('library-compile',shared+[str(work/'scanner_usb_linux.c'),'-lusb-1.0','-o',str(work/'libscan_usb_linux.so')])
library=(work/'libscan_usb_linux.so').read_bytes();(work/'libscan_usb_linux.so').chmod(0o500)
need(library[:6]==b'\x7fELF\x01\x01' and int.from_bytes(library[16:18],'little')==3 and
     int.from_bytes(library[18:20],'little')==40,'ARM32 shared library')
exports=run('library-exports',['/usr/bin/nm','-D','--defined-only',str(work/'libscan_usb_linux.so')]).decode('ascii')
exported_symbols=sorted(line.split()[-1] for line in exports.splitlines() if line.strip())
# The C fake fixture is also needed at its original package path by Python's
# integration test compiler. These are ordinary source copies, never libusb.
native=work/'driver_reimplementation/native';native.mkdir(mode=0o700)
for name in ('scanner_usb_linux.c','scanner_usb_linux.h'):(native/name).write_bytes((work/name).read_bytes())
program='import sys,json,unittest;sys.path.insert(0,'+repr(str(work))+');r=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromName("test_scanner_linux"));print(json.dumps(dict(tests=r.testsRun,success=r.wasSuccessful(),skips=len(r.skipped))));sys.exit(not r.wasSuccessful() or r.testsRun!='+str(MODEL_TEST_COUNT)+' or bool(r.skipped))'
python_result=json.loads(run('python-native-fake-tests',['/usr/bin/python3.11','-I','-S','-B','-c',program],allow_stderr=True))
usb=Path('/sys/bus/usb/devices/1-1.3')
for leaf,value in dict(idVendor='03f0',idProduct='042a',serial='000000000QHDAGR6PR1a',devpath='1.3',busnum='1',
    bConfigurationValue='1',bNumInterfaces='3').items():need((usb/leaf).read_text().strip()==value,'physical USB identity')
address=int((usb/'devnum').read_text())
need(1<=address<=127 and hashlib.sha256((usb/'descriptors').read_bytes()).hexdigest()==
     'e4969af455a2367264e76ae2a3ca9d45928224fadd4c54938ffeb212585b1f20','descriptor cache')
for index in range(3):
    driver=usb.parent/f'{usb.name}:1.{index}'/'driver'
    if os.path.lexists(driver):
        need(BUILD_ONLY and index==0 and driver.is_symlink() and driver.lstat().st_uid==0 and
             driver.resolve(strict=True)==Path('/sys/bus/usb/drivers/usblp'),'bound driver')
result=dict(stage='scan-settings-build-reviewed',directory=str(work),source_pins=pins,
    backend_sha256=hashlib.sha256(binary).hexdigest(),backend_bytes=len(binary),address=address,commands=commands,
    library_sha256=hashlib.sha256(library).hexdigest(),library_bytes=len(library),library_exports=exported_symbols,
    build_only=BUILD_ONLY,python_binding_tests=python_result,
    fake_scenarios=37,production_executions=0,usb_opened=False,services_modified=False,root_invocations=0)
(work/'build-result.json').write_text(json.dumps(result,sort_keys=True)+'\n')
print(json.dumps(result,sort_keys=True),flush=True)
