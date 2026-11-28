"""Ordinary-user C fixture only; all GDI+ and stream symbols are synthetic."""
import base64,hashlib,json,os,stat,struct,subprocess,sys
from pathlib import Path
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd()=='/'
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==(1000,1000,0o700)
work=parent/RUN_NAME;work.mkdir(mode=0o700)
for name,encoded in FILES.items():
    data=base64.b64decode(encoded,validate=True);assert hashlib.sha256(data).hexdigest()==PINS[name]
    path=work/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(data)
    path.chmod(0o400)
records=[]
def run(label,argv):
    r=subprocess.run(list(map(str,argv)),cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=240)
    (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
    records.append(dict(label=label,wait=r.returncode,stdout_sha256=hashlib.sha256(r.stdout).hexdigest()));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert not r.returncode and not r.stderr
    return r.stdout
native=work/'driver_reimplementation/native';binary=work/'fixture'
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DIMF_TEST_API','-I'+str(native)]
run('compile',flags+[native/'image_filter.c',native/'image_filter_win32.c',work/'test_image_filter.c','-lm','-o',binary])
decoded=[]
for case in CASES:
    assert case.replace('-','').isalnum();path=work/(case+'.bmp')
    stdout=run('test-'+case,[binary,case,*([path] if case in OUTPUTS else [])])
    if case=='numeric':assert json.loads(stdout)==EXPECTED_DIGEST
    else:assert stdout==(case+' image filter passed; synthetic GDI+/streams only\n').encode()
    if case in OUTPUTS:
        data=path.read_bytes();assert data[:2]==b'BM' and struct.unpack_from('<I',data,2)[0]==len(data) and struct.unpack_from('<I',data,10)[0]==54
        header,w,h,planes,depth,compression,size,xppm,yppm,colors,important=struct.unpack_from('<IiiHHIIiiII',data,14)
        row=(3*w+3)&~3;assert (header,planes,depth,compression,size,xppm,yppm,colors,important)==(40,1,24,0,row*h,0,0,0,0) and len(data)==54+row*h
        for y in range(h):
            line=data[54+(h-1-y)*row:54+(h-y)*row]
            assert line[3*w:]==b'\xe7'*(row-3*w)
            rgb=b''.join(line[x*3:x*3+3][::-1] for x in range(w))
            assert rgb==bytes(v for x in range(w) for v in ((x+y+11)%256,(y+7)%256,(x+3)%256))
        decoded.append(case)
blob=binary.read_bytes();assert blob[:5]==b'\x7fELF\x01' and int.from_bytes(blob[18:20],'little')==40
print(json.dumps(dict(result='ARMv6-image-filter-core-fixtures-passed',directory=str(work),source_pins=PINS,commands=records,
      scenarios=len(CASES),synthetic_bmp_decodes=decoded,numeric_digest=EXPECTED_DIGEST,pointer_bytes=4,
      executable=dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest()),synthetic_GDI=True,
      root_invocations=0,usb_opened=False,services_modified=False,pe_executions=0,physical_image_processed=False,driver_complete=False),sort_keys=True),flush=True)
