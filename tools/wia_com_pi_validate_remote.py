"""Ordinary-user COM/native WIA stream tests; FILES/PINS/CASES/RUN_NAME supplied."""
import base64,hashlib,json,os,runpy,stat,struct,subprocess,sys
from pathlib import Path
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/'
parent=Path('/home/jamie/m1136-driver-builds');m=parent.lstat();assert stat.S_ISDIR(m.st_mode) and (m.st_uid,m.st_gid,stat.S_IMODE(m.st_mode))==(1000,1000,0o700)
work=parent/RUN_NAME;work.mkdir(mode=0o700)
for n,b in FILES.items():
    data=base64.b64decode(b,validate=True);assert hashlib.sha256(data).hexdigest()==PINS[n]
    p=work/n;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(data)
    p.chmod(0o400)
native=work/'driver_reimplementation/native';records=[]
def run(label,args,expected=None):
    r=subprocess.run(list(map(str,args)),cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,timeout=240)
    (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
    records.append(dict(label=label,wait=r.returncode,stdout_sha256=hashlib.sha256(r.stdout).hexdigest()));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert r.returncode==0 and not r.stderr
    if expected is not None:assert r.stdout==expected
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-pthread','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DWA_TEST_API','-DSW_TEST_API','-I'+str(native)]
stems=('wia_properties','wia_services_win32','wia_formats','wia_capabilities','wia_tree','wia_tree_win32','wia_init','wia_init_win32','wia_hardware','wia_hardware_win32','wia_acquire','wia_acquire_win32','wia_item_actions','wia_item_actions_win32','wia_com','wia_com_win32')
run('compile-com',flags+[*[native/(s+'.c') for s in stems],work/'test_wia_com.c','-o',work/'com-fixture'])
run('com-fixture',[work/'com-fixture'],b'12 WIA hardware groups passed; registry, device port and event lifecycle; synthetic services only\n12 WIA initialization groups passed; root, flatbed, feeder, film, file and folder; synthetic services only\n12 WIA tree groups passed; 9 string faults; synthetic services only\n12 WIA capability groups passed; 25 allocation and 25 release faults; synthetic services only\n13 WIA format groups passed; synthetic services only\n13 WIA property groups passed; 198 requests; synthetic services only\n12 WIA COM groups passed; 33 method routes; 4000 concurrent reference cycles; synthetic services only\n')
stems=('wia_properties','wia_acquire','wia_acquire_win32','scanner_acquire','scanner_usb_win32','scanner_capture_port_win32')
run('compile-stream',flags+[*[native/(s+'.c') for s in stems],work/'test_wia_acquire.c','-o',work/'stream-fixture'])
suite=runpy.run_path(str(work/'test_wia_acquire.py'));assert tuple(CASES)==suite['CASES']
validator=suite['Acquire']();outputs=suite['OUTPUTS'];decoded=[]
for case in CASES:
    assert case.replace('-','').isalnum()
    image=work/(case+'.bin');export=case in outputs
    run('stream-'+case,[work/'stream-fixture',case,*([image] if export else [])],(case+' WIA stream acquisition passed; synthetic API only\n').encode())
    if export:validator.decode(image.read_bytes(),case);decoded.append(case)
for case in ('brightness','contrast','tone-limits','tone-limits-reverse','tone-int32'):
    assert (work/(case+'.bin')).read_bytes()==(work/'gray.bin').read_bytes()
assert (work/'tone-raw-color.bin').read_bytes()==(work/'raw-color-r1.bin').read_bytes()
assert (work/'tone-bmp-mono.bin').read_bytes()==(work/'bmp-mono9.bin').read_bytes()
actions=runpy.run_path(str(work/'test_wia_item_actions.py'));assert tuple(ACTION_CASES)==actions['CASES'] and len(ACTION_CASES)==25
run('compile-actions',flags+[native/'wia_properties.c',native/'wia_item_actions.c',work/'test_wia_item_actions.c','-o',work/'actions-fixture'])
for case in ACTION_CASES:
    assert case.replace('-','').isalnum()
    run('actions-'+case,[work/'actions-fixture',case],(case+' WIA item action passed; synthetic services only\n').encode())
binaries={}
for name in ('com-fixture','stream-fixture','actions-fixture'):
    b=(work/name).read_bytes();assert b[:5]==b'\x7fELF\x01' and int.from_bytes(b[18:20],'little')==40
    binaries[name]=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
print(json.dumps(dict(result='armv6-wia-com-and-native-stream-fixtures-passed',directory=str(work),groups=12,hardware_groups=12,initialization_groups=12,tree_groups=12,tree_string_faults=9,capability_groups=12,capability_allocation_faults=25,capability_release_faults=25,format_groups=13,property_groups=13,property_requests=198,method_routes=33,concurrent_reference_cycles=4000,stream_scenarios=len(CASES),item_action_scenarios=len(ACTION_CASES),standard_transfer_sequence=True,item_action_quarantine=True,real_file_deletions=0,independent_image_decodes=decoded,independent_bmp_decodes=[c for c in decoded if outputs[c]['format']=='bmp'],independent_raw_decodes=[c for c in decoded if outputs[c]['format']=='raw'],commands=records,source_pins=PINS,binaries=binaries,pointer_bytes=4,root_invocations=0,usb_opened=False,services_modified=False,pe_executions=0,physical_scan_executed=False,driver_complete=False),sort_keys=True),flush=True)
