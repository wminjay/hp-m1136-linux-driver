# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed package inventory and read-only verification, usable as sealed source."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat

DRIVER_MODULES=('__init__','loader','scanner_settings','scanner_wire','scanner_rows','scanner_session','scanner_transport',
    'scanner_completion','scanner_bridge','scanner_linux','scanner_capture','scanner_capture_files','scanner_capture_profile',
    'scanner_capture_run','usb_lease')
SOURCES=tuple('driver_reimplementation/'+name+'.py' for name in DRIVER_MODULES)+(
    'tools/scan_capture_once.py','tools/print_first_page_issue.py','tools/scan_capture_package.py')
FILES=SOURCES+('root-payload.json','root-sources.json','template.bin','libscan_usb_linux.so')
QUALIFICATION_FILE='scan-1200-qualified.json'
RGB_QUALIFICATION_FILE='scan-rgb-1200-configured.json'
RGB_CONSUMPTION_FILE='scan-rgb-1200-capture-consumed.json'
CAPTURE_UID=1000


def need(value,reason):
    if not value:raise ValueError(reason)


def encoded(value):return (json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)+'\n').encode()


def configuration_reference(name):
    need(type(name) is str and re.fullmatch('scan-config-package-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',name),
         'known configuration package name')
    return name


def idle_observation_path(name, capture):
    need(type(name) is str and re.fullmatch(r'/var/tmp/m1136-natural-idle\.[A-Za-z0-9]{6}',name),
         'known Pi idle observation directory')
    need(capture['resolution_dpi']==150 and capture['mode']=='Gray8' and capture['rect']==[0,0,100,100] and
         capture.get('profile') is None,'fixed 150 dpi post-idle scan')
    return Path(name)


def kernel_boot_id():
    boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-','')
    need(re.fullmatch('[0-9a-f]{32}',boot),'kernel boot identity')
    return boot


def usb_node_identity(address):
    s=os.lstat('/dev/bus/usb/001/%03d'%address)
    need(stat.S_ISCHR(s.st_mode) and s.st_rdev==os.makedev(189,address-1),'fixed USB node identity')
    return (s.st_dev,s.st_ino,s.st_rdev,s.st_ctime_ns)


def qualification(boot,address,node,library_sha256,capture):
    return encoded(dict(schema='m1136-gray-1200-configured-v1',boot_id=boot,address=address,
                        node_identity=list(node),library_sha256=library_sha256,
                        template_sha256=capture['template_sha256'],settings_sha256=capture['settings_sha256']))


def require_qualification(fd,boot,address,node,library_sha256,capture):
    s=os.fstat(fd)
    need(stat.S_ISREG(s.st_mode) and (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode),s.st_nlink)==(0,0,0o400,1)
         and 0<s.st_size<=1024,'root-owned 1200 dpi configuration receipt')
    need(os.pread(fd,1025,0)==qualification(boot,address,node,library_sha256,capture),
         '1200 dpi configuration receipt must match this boot, USB node and exact settings')


def sha256_pin(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{64}',value)


def rgb_qualification_reference(plan):
    from driver_reimplementation.scanner_capture_profile import RGB_1200
    capture=plan['capture']
    pin=plan.get('rgb_qualification_sha256')
    if capture.get('profile')!=RGB_1200.capture:
        need('rgb_qualification_sha256' not in plan,'RGB receipt belongs to the RGB 1200 dpi capture profile')
        return None
    RGB_1200.check(capture['mode'],capture['resolution_dpi'],capture['rect'])
    need(capture['schema']=='m1136-one-rgb-scan-v1' and capture['source']=='Flatbed' and
         capture['settings_sha256']==RGB_1200.set_sha256 and
         capture['expected_width'] is None and capture['expected_rows'] is None and
         sha256_pin(pin),'fixed RGB 1200 dpi capture and independently pinned receipt required')
    return configuration_reference(plan.get('qualified_by')),pin


def root_record(fd):
    before=os.fstat(fd)
    need(stat.S_ISREG(before.st_mode) and (before.st_uid,before.st_gid,stat.S_IMODE(before.st_mode),before.st_nlink)==
         (0,0,0o400,1) and 0<before.st_size<=2048,'root-owned RGB qualification record')
    raw=os.pread(fd,2049,0)
    after=os.fstat(fd)
    need((before.st_dev,before.st_ino,before.st_mode,before.st_uid,before.st_gid,before.st_nlink,before.st_size,
          before.st_mtime_ns,before.st_ctime_ns)==
         (after.st_dev,after.st_ino,after.st_mode,after.st_uid,after.st_gid,after.st_nlink,after.st_size,
          after.st_mtime_ns,after.st_ctime_ns) and len(raw)==after.st_size,
         'RGB qualification record changed')
    row=json.loads(raw)
    need(type(row) is dict and encoded(row)==raw,'canonical RGB qualification record')
    return raw,row


def require_rgb_qualification(fd,pin,boot,address,node,library_pin,capture):
    from driver_reimplementation.scanner_capture_profile import RGB_1200
    raw,row=root_record(fd)
    need(sha256_pin(pin) and hashlib.sha256(raw).hexdigest()==pin,'RGB qualification receipt pin')
    RGB_1200.check(capture['mode'],capture['resolution_dpi'],capture['rect'])
    need(capture.get('profile')==RGB_1200.capture and capture['settings_sha256']==RGB_1200.set_sha256,
         'exact RGB capture profile and SET')
    qualified_node=row.get('node_identity')
    need(type(qualified_node) is list and len(qualified_node)==4 and all(type(v) is int for v in qualified_node) and
         qualified_node[:3]==list(node[:3]),'qualified RGB USB node changed')
    need(sha256_pin(row.get('package_sha256')) and sha256_pin(row.get('manifest_sha256')),'RGB qualification evidence pins')
    expected=dict(schema='m1136-rgb-1200-configured-v1',boot_id=boot,address=address,node_identity=qualified_node,
                  library_sha256=library_pin,profile=RGB_1200.configuration,mode=RGB_1200.mode,resolution_dpi=1200,
                  rect=list(RGB_1200.rect),template_sha256=capture['template_sha256'],
                  settings_sha256=RGB_1200.set_sha256,package_sha256=row['package_sha256'],manifest_sha256=row['manifest_sha256'])
    need(raw==encoded(expected),'RGB qualification must match this boot, USB address, library and reviewed settings')
    return row


def rgb_port_from_proof(directory,receipt,capture):
    lines=read(directory,'events.jsonl',256*1024,0o600,owner=0).splitlines()
    rows=[json.loads(line) for line in lines]
    need(0<len(rows)<=96 and all(row['sequence']==index for index,row in enumerate(rows)),'RGB root evidence sequence')
    def event(name):
        matches=[row for row in rows if row['event']==name]
        need(len(matches)==1,'RGB configuration event '+name)
        return matches[0]
    begin=event('window-begin'); paused=event('paused-census'); child=event('child-wait-return')
    checked=event('known-child-cleanup'); cleanup=event('cleanup-census'); final=event('window-finished')
    need(rows[-1]==final and begin['package_sha256']==receipt['package_sha256'] and begin['configuration_only'] is True and
         begin['sequence']<paused['sequence']<child['sequence']<checked['sequence']<cleanup['sequence']<final['sequence'],
         'finished RGB configuration window')
    proof={name:value for name,value in checked.items() if name not in ('sequence','event')}
    need(proof==final['verification'] and proof['classification']=='known-settings-acknowledged-released-without-start' and
         proof['set_acknowledged'] is True and proof['start_sent'] is False and proof['protocol_released'] is True and
         proof['manifest_sha256']==receipt['manifest_sha256'],'independent RGB SET/RELEASE/no-START proof')
    raw=read(directory,'child.stdout',65536,0o600,owner=0)
    need(child['returncode']==130 and child['stdout_bytes']==len(raw) and child['stderr_bytes']==0 and
         read(directory,'child.stderr',0,0o600,owner=0)==b'','known configuration child exit')
    observed=json.loads(raw); configured=dict(capture,profile=receipt['profile'])
    need(observed['plan']==configured and observed['manifest_sha256']==receipt['manifest_sha256'] and
         observed['configuration_only'] is True and observed['configuration_complete'] is True and
         observed['scan_may_have_started'] is False and
         observed['guarded_segment_counts']==[1,4] and observed['protocol_ownership']=='none' and
         observed['native_pending'] is False and observed['local_closed'] is True and observed['query_local_closed'] is True,
         'exact qualified RGB child behavior')
    port=cleanup['scan_port_identity']
    need(type(port) is list and len(port)==2 and all(type(v) is int for v in port) and
         port==paused['scan_port_identity'] and cleanup['node_identity']==receipt['node_identity'] and
         paused['node_identity'][:3]==receipt['node_identity'][:3] and
         paused['scan_interface_identity']==cleanup['scan_interface_identity'],'same qualified USB physical port')
    return tuple(port)


def rgb_consumption(pin,package_pin,port):
    need(sha256_pin(pin) and sha256_pin(package_pin),'RGB qualification and prepared capture pins')
    return encoded(dict(schema='m1136-rgb-1200-capture-consumption-v1',qualification_sha256=pin,
                        capture_package_sha256=package_pin,port_identity=list(port)))


def consume_rgb_qualification(directory,pin,package_pin,port):
    raw=rgb_consumption(pin,package_pin,port)
    fd=os.open(RGB_CONSUMPTION_FILE,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o400,dir_fd=directory)
    try:
        need(os.write(fd,raw)==len(raw),'durable RGB qualification consumption')
        os.fsync(fd)
        os.fsync(directory)
    finally:os.close(fd)
    return os.open(RGB_CONSUMPTION_FILE,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=directory)


def require_rgb_consumption(fd,pin,package_pin,port):
    raw,_=root_record(fd)
    need(raw==rgb_consumption(pin,package_pin,port),'RGB qualification consumption and physical port binding')


def manifest(files,plan):
    from driver_reimplementation.scanner_capture_profile import capture_1200_selected
    need(set(files)==set(FILES),'fixed capture package inventory')
    need(all(type(data) is bytes and len(data)<=1000000 for data in files.values()),'package file bound')
    capture=plan['capture']
    if 'idle_observation' in plan:
        idle_observation_path(plan['idle_observation'],capture)
    rgb=rgb_qualification_reference(plan)
    if not rgb and capture_1200_selected(capture.get('profile'),capture['mode'],capture['resolution_dpi'],capture['rect']):
        configuration_reference(plan.get('qualified_by'))
        need(capture['expected_width'] is None and capture['expected_rows'] is None,'measure 1200 dpi dimensions')
    elif not rgb:
        need('qualified_by' not in plan,'configuration receipt belongs to the 1200 dpi capture profile')
    return encoded(dict(schema='m1136-capture-package-v1',plan=plan,
        files={name:dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),mode=0o500 if name.endswith('.so') else 0o400)
               for name,data in sorted(files.items())}))


def read(root,name,maximum,mode,owner=1000,group=None):
    if group is None:group=owner
    parts=name.split('/');need(1<=len(parts)<=2 and all(re.fullmatch('[A-Za-z0-9_.-]+',p) and p not in ('.','..') for p in parts),'fixed relative leaf')
    with ExitStack() as stack:
        parent=root
        if len(parts)==2:
            parent=os.open(parts[0],os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=root);stack.callback(os.close,parent)
            s=os.fstat(parent);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(owner,group,0o700),'private source subdirectory')
        fd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=parent);stack.callback(os.close,fd)
        before=os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and (before.st_uid,before.st_gid,stat.S_IMODE(before.st_mode),before.st_nlink)==
             (owner,group,mode,1) and 0<=before.st_size<=maximum,'fixed private file metadata')
        data=os.pread(fd,maximum+1,0);after=os.fstat(fd)
        need(len(data)==before.st_size and (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==
             (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'private file changed while reading')
        return data


def verify(directory,pin,*,allow_control=False):
    path=Path(directory)
    try:
        home=Path(pwd.getpwuid(CAPTURE_UID).pw_dir)
    except KeyError as exc:
        raise ValueError('configured capture account is missing') from exc
    need(home.is_absolute() and path.parent==home/'m1136-driver-builds' and
         re.fullmatch('scan-capture-package-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',path.name) and path.resolve(strict=True)==path,'fixed capture package path')
    with ExitStack() as stack:
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,fd)
        s=os.fstat(fd);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(1000,1000,0o700),'private capture package')
        raw=read(fd,'package.json',100000,0o400)
        need(hashlib.sha256(raw).hexdigest()==pin,'independently pinned capture package')
        row=json.loads(raw);need(row['schema']=='m1136-capture-package-v1' and set(row['files'])==set(FILES),'capture package schema')
        files={}
        for name,fact in row['files'].items():
            need(fact['mode']==(0o500 if name.endswith('.so') else 0o400),'package file mode')
            data=read(fd,name,1000000,fact['mode'])
            need(len(data)==fact['bytes'] and hashlib.sha256(data).hexdigest()==fact['sha256'],'package file pin')
            files[name]=data
        need(manifest(files,row['plan'])==raw,'canonical package manifest')
        expected={name.split('/')[0] for name in FILES}|{'package.json'}
        if allow_control:expected.add('root-control')
        need(set(os.listdir(fd))==expected,'unexpected package entry')
        for parent in ('tools','driver_reimplementation'):
            child=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd);stack.callback(os.close,child)
            need(set(os.listdir(child))=={name.split('/')[1] for name in FILES if name.startswith(parent+'/')},'unexpected source entry')
    return row
