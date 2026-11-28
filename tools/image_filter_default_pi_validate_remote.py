"""Synthetic default Win32 services, processing and COM regression on ARMv6."""
import base64,ctypes,hashlib,json,os,stat,struct,subprocess,sys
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
    r=subprocess.run(list(map(str,argv)),cwd='/',env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},stdin=subprocess.DEVNULL,capture_output=True,close_fds=True,timeout=90)
    (work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr)
    records.append(dict(label=label,wait=r.returncode,stdout_sha256=hashlib.sha256(r.stdout).hexdigest()));(work/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
    assert not r.returncode and not r.stderr
    return r.stdout
native=work/'driver_reimplementation/native';binary=work/'fixture';com=work/'com';header=work/'header.so'
flags=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DIMF_TEST_API','-I'+str(native)]
sources=('image_filter.c','image_filter_win32.c','image_filter_com.c','image_filter_raw_header.c','image_filter_raw.c','image_filter_com_win32.c')
run('compile-default',flags+[native/n for n in sources]+[work/'test_image_filter_default.c','-lm','-o',binary])
run('compile-com',flags+[native/'image_filter_com.c',work/'test_image_filter_com.c','-o',com])
run('compile-header',flags+['-shared','-fPIC',native/'image_filter_raw_header.c','-o',header])
for case in CASES:
    assert case.replace('-','').isalnum()
    assert run('default-'+case,[binary,case])==(case+' default image filter passed; synthetic Windows/GDI/WIA only\n').encode()
for case in COM_CASES:
    assert run('com-'+case,[com,case])==(case+' image filter COM passed; synthetic services only\n').encode()
lib=ctypes.CDLL(str(header));lib.ifr_header.argtypes=[ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_void_p];lib.ifr_header.restype=ctypes.c_int32
def f32(n):return struct.unpack('<f',struct.pack('<f',n))[0]
digest=hashlib.sha256();checked=0
for mode in (1,2):
    for dpi in range(2401):
        data=bytearray(80)
        for at,n in {0:0x57415257,4:0x10000,8:80,12:dpi,16:dpi,20:3,24:2,32:24,36:3,60:2,68:24}.items():struct.pack_into('<I',data,at,n)
        data[44:47]=bytes([8,8,8]);out=ctypes.create_string_buffer(80)
        assert lib.ifr_header(mode,1,bytes(data),out)==0
        expected=dpi*10320609//262144 if mode==1 else int(f32(f32(dpi)*f32(10320609/262144)))
        assert struct.unpack_from('<ii',out.raw,38)==(expected,expected);digest.update(out.raw[:54]);checked+=1
    for ppm in range(-2400,2401):
        data=bytearray(54);data[:2]=b'BM'
        for at,n in {10:54,14:40,18:3,22:2,34:24,38:ppm&0xffffffff,42:ppm&0xffffffff}.items():struct.pack_into('<I',data,at,n)
        data[26]=1;data[28]=24;out=ctypes.create_string_buffer(80);assert lib.ifr_header(mode,2,bytes(data),out)==0
        expected=(abs(ppm)*262144//10320609)*(1 if ppm>=0 else -1) if mode==1 else int(f32(f32(ppm)/f32(10320609/262144)))
        assert struct.unpack_from('<II',out.raw,12)==(expected&0xffffffff,expected&0xffffffff);digest.update(out.raw);checked+=1
objects={}
for p in (binary,com,header):
    blob=p.read_bytes();assert blob[:5]==b'\x7fELF\x01' and int.from_bytes(blob[18:20],'little')==40
    objects[p.name]=dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest())
print(json.dumps(dict(result='ARMv6-default-image-filter-fixtures-passed',directory=str(work),source_pins=PINS,commands=records,
      default_scenarios=len(CASES),prior_COM_scenarios=len(COM_CASES),header_oracle_cases=checked,header_sha256=digest.hexdigest(),pointer_bytes=4,objects=objects,
      synthetic_Windows_GDI_WIA=True,root_invocations=0,usb_opened=False,services_modified=False,pe_executions=0,physical_image_processed=False,driver_complete=False),sort_keys=True),flush=True)
