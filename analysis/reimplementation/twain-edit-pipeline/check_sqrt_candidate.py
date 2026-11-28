"""Unwired square-root candidate versus original parameter witnesses and binary64."""
from pathlib import Path
import ctypes as C,datetime,json,math,random,secrets,struct,subprocess,time
from generate_original import HERE,ROOT,pin
def main():
    start=time.monotonic();work=HERE/('sqrt-candidate-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700);source=HERE/'preview_sqrt_candidate.c';r=subprocess.run(['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-fPIC',str(source),'-o',str(work/'candidate.dylib')],capture_output=True,timeout=30)
    for n in ('stdout','stderr'):(work/('compile.'+n)).write_bytes(getattr(r,n))
    assert not r.returncode and not r.stderr,r.stderr;lib=C.CDLL(str(work/'candidate.dylib'));lib.pc_ratio_bits.argtypes=[C.c_uint32,C.c_uint32];lib.pc_ratio_bits.restype=C.c_uint64;lib.pc_level.argtypes=[C.c_int32,C.c_uint32,C.c_uint32,C.c_uint16];lib.pc_level.restype=C.c_int32
    acquired=0
    for name in ('preview-sharp-compensation.json','preview-sharp-rounding.json'):
        data=json.loads((HERE/name).read_bytes())
        for row in data['rows']:
            if not row['preview'] or not row['has_master']:continue
            actual=lib.pc_level(row['level'],row['target_height'],row['master_height'],row['pixel']);assert actual==row['effective'],(row,actual);acquired+=1
    rng=random.Random(0x113650);pairs=[(1,n) for n in range(1,65536)]+[(n,65535) for n in range(1,65536)]+[(rng.randrange(1,65536),rng.randrange(1,65536)) for _ in range(100000)]
    for height,master in pairs:
        expected=struct.unpack('<Q',struct.pack('<d',math.sqrt(height/master)))[0];assert lib.pc_ratio_bits(height,master)==expected,(height,master)
    result=dict(result='PASS-unwired-binary64-sqrt-candidate',source=pin(source.read_bytes()),original_branch_cases=acquired,binary64_sqrt_pairs=len(pairs),host_math_sqrt_is_secondary_reference=True,driver_wired=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));print(str(work))
if __name__=='__main__':main()
