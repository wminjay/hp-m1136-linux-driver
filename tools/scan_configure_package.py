"""Fixed package inventory and read-only verification, usable as sealed source."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from driver_reimplementation.scanner_capture_profile import CONFIGURE_1200, RGB_1200, STRIP_CONFIGURATIONS_1200, configure_1200_selected

DRIVER_MODULES=('__init__','loader','scanner_settings','scanner_wire','scanner_rows','scanner_session','scanner_transport',
    'scanner_completion','scanner_bridge','scanner_linux','scanner_capture','scanner_capture_files','scanner_capture_profile',
    'scanner_capture_run','scanner_configure','usb_lease')
SOURCES=tuple('driver_reimplementation/'+name+'.py' for name in DRIVER_MODULES)+(
    'tools/scan_capture_once.py','tools/print_first_page_issue.py','tools/scan_configure_once.py',
    'tools/scan_capture_package.py','tools/scan_capture_verify.py','tools/scan_configure_verify.py',
    'tools/scan_configure_package.py','tools/scan_configure_root.py')
FILES=SOURCES+('root-payload.json','root-sources.json','template.bin','libscan_usb_linux.so')
RGB_QUALIFICATION_FILE='scan-rgb-1200-configured.json'


def need(value,reason):
    if not value:raise ValueError(reason)


def encoded(value):return (json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)+'\n').encode()


def configuration_arguments(capture):
    profile=capture.get('profile')
    need(capture.get('expected_rows') is None and capture.get('expected_width') is None,
         'configuration package cannot select image dimensions')
    if profile is None:
        need(capture['resolution_dpi']==150 and capture['mode']=='Gray8','default configuration profile')
        return []
    if profile==RGB_1200.configuration:
        RGB_1200.check(capture['mode'],capture['resolution_dpi'],capture['rect'])
        need(capture['schema']=='m1136-one-rgb-scan-v1' and capture['source']=='Flatbed' and
             capture['settings_sha256']==RGB_1200.set_sha256,'reviewed RGB 1200 dpi SET')
    elif isinstance(profile,str) and profile in STRIP_CONFIGURATIONS_1200:
        strip=STRIP_CONFIGURATIONS_1200[profile]
        strip.check(capture['mode'],capture['resolution_dpi'],capture['rect'])
        schema='m1136-one-rgb-scan-v1' if strip.mode=='RGB8' else 'm1136-one-gray-scan-v1'
        need(capture['schema']==schema and capture['source']=='Flatbed' and
             capture['settings_sha256']==strip.set_sha256,f'reviewed {strip.mode} 1200 dpi strip SET')
    else:
        need(configure_1200_selected(profile,capture['mode'],capture['resolution_dpi'],capture['rect']),
             'reviewed 1200 dpi configuration profile')
    return ['--profile',profile,'--device-lock','/var/lib/m1136-independent/usb.lease']


def may_issue_capture_grant(profile):
    return profile in (CONFIGURE_1200, RGB_1200.configuration)


def restored_result(profile, verification, child_wait):
    if profile in STRIP_CONFIGURATIONS_1200 and not (
        child_wait==130 and verification['classification']=='known-settings-acknowledged-released-without-start' and
        verification['set_acknowledged'] is True and verification['protocol_released'] is True and
        verification['start_sent'] is False
    ):
        return 'scan-config-window-set-not-acknowledged'
    return 'scan-config-window-finished'


def rgb_qualification(boot,address,node,library_pin,capture,package_pin,verified):
    need(capture.get('profile')==RGB_1200.configuration and configuration_arguments(capture),
         'RGB configure-only qualification profile')
    need(verified['classification']=='known-settings-acknowledged-released-without-start' and
         verified['set_acknowledged'] is True and verified['protocol_released'] is True and
         verified['start_sent'] is False,'independently verified RGB configuration and release')
    manifest_pin=verified['manifest_sha256']
    need(all(isinstance(pin,str) and re.fullmatch('[0-9a-f]{64}',pin) for pin in
             (library_pin,capture['template_sha256'],package_pin,manifest_pin)),'qualification SHA-256 pins')
    return encoded(dict(schema='m1136-rgb-1200-configured-v1',boot_id=boot,address=address,
                        node_identity=list(node),library_sha256=library_pin,profile=RGB_1200.configuration,
                        mode='RGB8',resolution_dpi=1200,rect=list(RGB_1200.rect),
                        template_sha256=capture['template_sha256'],settings_sha256=capture['settings_sha256'],
                        package_sha256=package_pin,manifest_sha256=manifest_pin))


def manifest(files,plan):
    need(set(files)==set(FILES),'fixed capture package inventory')
    need(all(type(data) is bytes and len(data)<=1000000 for data in files.values()),'package file bound')
    configuration_arguments(plan['capture'])
    return encoded(dict(schema='m1136-configure-package-v1',plan=plan,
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
    need(path.parent==Path('/home/jamie/m1136-driver-builds') and
         re.fullmatch('scan-config-package-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',path.name) and path.resolve(strict=True)==path,'fixed capture package path')
    with ExitStack() as stack:
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,fd)
        s=os.fstat(fd);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(1000,1000,0o700),'private capture package')
        raw=read(fd,'package.json',100000,0o400)
        need(hashlib.sha256(raw).hexdigest()==pin,'independently pinned capture package')
        row=json.loads(raw);need(row['schema']=='m1136-configure-package-v1' and set(row['files'])==set(FILES),'capture package schema')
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
