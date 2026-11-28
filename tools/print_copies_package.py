"""Fixed one-shot two-copy package inventory; no device operations."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from tools.scan_capture_package import read,need,encoded
from tools.management_package import SOURCES as MANAGEMENT_SOURCES

SOURCES=MANAGEMENT_SOURCES+('driver_reimplementation/print_copies_run.py','tools/print_copies_once.py')
FILES=SOURCES+('root-payload.json','root-sources.json','libdevice_usb_linux.so','job.bin')


def manifest(files,plan):
    need(set(files)==set(FILES) and all(type(data) is bytes and len(data)<=1000000 for data in files.values()),'two-copy inventory')
    return encoded(dict(schema='m1136-two-copy-package-v1',plan=plan,
        files={name:dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),mode=0o500 if name.endswith('.so') else 0o400)
               for name,data in sorted(files.items())}))


def verify(directory,pin,*,allow_control=False):
    path=Path(directory)
    need(path.parent==Path('/home/jamie/m1136-driver-builds') and
         re.fullmatch('print-copies-package-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',path.name) and path.resolve(strict=True)==path,'fixed two-copy path')
    with ExitStack() as stack:
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,fd)
        s=os.fstat(fd);need((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(1000,1000,0o700),'private two-copy package')
        raw=read(fd,'package.json',100000,0o400);need(hashlib.sha256(raw).hexdigest()==pin,'two-copy package pin')
        row=json.loads(raw);need(row['schema']=='m1136-two-copy-package-v1' and set(row['files'])==set(FILES),'two-copy schema')
        files={}
        for name,fact in row['files'].items():
            need(fact['mode']==(0o500 if name.endswith('.so') else 0o400),'two-copy file mode')
            data=read(fd,name,1000000,fact['mode'])
            need(len(data)==fact['bytes'] and hashlib.sha256(data).hexdigest()==fact['sha256'],'two-copy content pin');files[name]=data
        need(manifest(files,row['plan'])==raw,'canonical two-copy manifest')
        expected={name.split('/')[0] for name in FILES}|{'package.json'}
        if allow_control:expected.add('root-control')
        need(set(os.listdir(fd))==expected,'two-copy package entries')
        for parent in ('tools','driver_reimplementation'):
            child=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd);stack.callback(os.close,child)
            need(set(os.listdir(child))=={name.split('/')[1] for name in FILES if name.startswith(parent+'/')},'two-copy source entries')
    return row
