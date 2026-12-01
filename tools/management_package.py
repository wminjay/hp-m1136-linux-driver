"""Fixed inventory for the native management read package; no device actions."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from tools.scan_capture_package import read,need,encoded

SOURCES=('driver_reimplementation/__init__.py','driver_reimplementation/device_linux.py',
    'driver_reimplementation/scanner_transport.py','driver_reimplementation/scanner_wire.py',
    'driver_reimplementation/loader.py','driver_reimplementation/scanner_settings.py',
    'driver_reimplementation/scanner_session.py','driver_reimplementation/scanner_completion.py',
    'driver_reimplementation/scanner_capture_files.py','driver_reimplementation/scanner_capture_profile.py',
    'driver_reimplementation/management_protocol.py',
    'driver_reimplementation/management_run.py','driver_reimplementation/usb_lease.py','device_protocol.py','tools/management_once.py',
    'tools/print_first_page_issue.py')
FILES=SOURCES+('root-payload.json','root-sources.json','libdevice_usb_linux.so')


def manifest(files,plan):
    need(set(files)==set(FILES) and all(type(data) is bytes and len(data)<=1000000 for data in files.values()),'management inventory')
    return encoded(dict(schema='m1136-management-package-v1',plan=plan,
        files={name:dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),mode=0o500 if name.endswith('.so') else 0o400)
               for name,data in sorted(files.items())}))


def verify(directory,pin,*,allow_control=False):
    path=Path(directory)
    need(path.parent==Path('/home/jamie/m1136-driver-builds') and
         re.fullmatch('management-package-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',path.name) and path.resolve(strict=True)==path,'fixed management path')
    with ExitStack() as stack:
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,fd)
        s=os.fstat(fd);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(1000,1000,0o700),'private management package')
        raw=read(fd,'package.json',100000,0o400);need(hashlib.sha256(raw).hexdigest()==pin,'management package pin')
        row=json.loads(raw);need(row['schema']=='m1136-management-package-v1' and set(row['files'])==set(FILES),'management schema')
        files={}
        for name,fact in row['files'].items():
            need(fact['mode']==(0o500 if name.endswith('.so') else 0o400),'management file mode')
            data=read(fd,name,1000000,fact['mode'])
            need(len(data)==fact['bytes'] and hashlib.sha256(data).hexdigest()==fact['sha256'],'management content pin');files[name]=data
        need(manifest(files,row['plan'])==raw,'canonical management manifest')
        expected={name.split('/')[0] for name in FILES}|{'package.json'}
        if allow_control:expected.add('root-control')
        need(set(os.listdir(fd))==expected,'management package entries')
        for parent in ('tools','driver_reimplementation'):
            child=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd);stack.callback(os.close,child)
            need(set(os.listdir(child))=={name.split('/')[1] for name in FILES if name.startswith(parent+'/')},'management source entries')
    return row
