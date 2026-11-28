"""Independent high precision, acquired-code CPU and native-library evidence."""
from pathlib import Path
import ctypes,hashlib,json,math,random,struct,subprocess,time
import mpmath,unicorn
from emulate_original import Original
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
class Result(ctypes.Structure):_fields_=[('bits',ctypes.c_uint64),('range',ctypes.c_uint32),('integer',ctypes.c_uint32)]
def bits(value):return struct.unpack('<Q',struct.pack('<d',value))[0]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def main():
    binary=HERE/'math-qualified.dylib'
    args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-fPIC',str(ROOT/'driver_reimplementation/native/print_math.c'),str(ROOT/'driver_reimplementation/native/print_math_power.c'),'-o',str(binary)]
    r=subprocess.run(args,capture_output=True,timeout=45)
    (HERE/'numeric-build.stdout').write_bytes(r.stdout);(HERE/'numeric-build.stderr').write_bytes(r.stderr);assert r.returncode==0 and not r.stderr
    library=ctypes.CDLL(str(binary));power=library.npm_power;power.argtypes=[ctypes.c_uint64,ctypes.c_uint64,ctypes.POINTER(Result)];power.restype=ctypes.c_int
    gamma=library.npm_gamma;gamma.argtypes=[ctypes.POINTER(ctypes.c_uint32),ctypes.c_uint32,ctypes.c_uint32];gamma.restype=ctypes.c_int
    rng=random.Random(113603);vectors=[(2.,float(n)) for n in range(-1075,1025)]
    vectors.extend((math.ldexp(rng.uniform(1,2),rng.randrange(-1022,1023)),rng.uniform(-8,8)) for _ in range(6000))
    vectors.extend((math.nextafter(1.,direction),y) for direction in (0.,2.) for y in (1.,-1.,0.5,-0.5,1e6,-1e6,1e16,-1e16,1e100,-1e100))
    numeric=[];maximum=0
    for a,b in vectors:
        expected=[]
        for precision in (256,512):
            with mpmath.workprec(precision):expected.append(bits(float(mpmath.power(mpmath.mpf(a),mpmath.mpf(b)))))
        assert expected[0]==expected[1],(a,b,expected)
        result=Result();assert power(bits(a),bits(b),ctypes.byref(result))==1
        delta=abs(result.bits-expected[1]);maximum=max(maximum,delta)
        assert delta<=2,(a,b,hex(result.bits),hex(expected[1]),delta)
        numeric.append(dict(x=hex(bits(a)),y=hex(bits(b)),bits=hex(result.bits),expected=hex(expected[1]),ulp=delta,range=result.range))
    # NaN/zero/infinity selection uses the acquired helper's bypass=1 mode.
    # This is NOT its default CRT error handler or physical x87 validation.
    values=[bits(v) for v in (0.,-0.,.5,-.5,1.,-1.,2.,-2.,3.,-3.,1e-300,-1e-300,math.inf,-math.inf)]+[0x7ff8000000000001,0x7ff8000000000021,0xfff8000000000001,0x7ff0000000000001,0xfff0000000000021]
    original=Original(bypass=1);matrix=[];finite_differences=[];special_count=0
    for a in values:
        for b in values:
            result=Result();assert power(a,b,ctypes.byref(result))==1
            expected,observation=original.power(a,b);row=dict(x=hex(a),y=hex(b),bits=hex(result.bits),expected=hex(expected),original=observation)
            special=(a&0x7fffffffffffffff)>=0x7ff0000000000000 or (b&0x7fffffffffffffff)>=0x7ff0000000000000 or not a&0x7fffffffffffffff or not b&0x7fffffffffffffff or result.range==1
            if special:assert result.bits==expected,row;special_count+=1
            elif result.bits!=expected:finite_differences.append(row)
            matrix.append(row)
    # Default original globals, bounded gamma calls, no imports or CRT hooks.
    original=Original();gamma_rows=[];compared=0
    for n in (16,256,4096):
        for g in (0,50,100,250,500,1000,1500,2200,5000,10000,10001):
            values=list(range(n));table=(ctypes.c_uint32*n)(*values)
            status=gamma(table,n,g);assert status==(2 if g in (0,1000,10001) else 1)
            expected,observation=original.gamma(values,g);actual=b''.join(struct.pack('<I',v) for v in table)
            differences=[i for i in range(n) if actual[4*i:4*i+4]!=expected[4*i:4*i+4]]
            gamma_rows.append(dict(entries=n,gamma=g,equal=not differences,differences=differences[:16],original=observation,sha256=sha(actual)))
            assert not differences,gamma_rows[-1];compared+=n
    result=dict(result='PASS-numerical-core-and-gamma-only',high_precision_vectors=len(numeric),maximum_observed_ulp=maximum,reference_precisions=[256,512],mpmath=mpmath.__version__,unicorn=unicorn.__version__,original_matrix_cases=len(matrix),original_special_value_cases=special_count,original_finite_differences=len(finite_differences),original_gamma_tables=len(gamma_rows),original_gamma_values=compared,original_default_globals_gamma=True,original_default_CRT_power_error_handling=False,Windows_execution=False,physical_x87_execution=False,hardware_FPU_status_compatible=False,driver_complete=False)
    for name,data in [('high-precision-vectors.json',numeric),('original-value-matrix.json',matrix),('original-finite-differences.json',finite_differences),('original-gamma-comparison.json',gamma_rows),('numeric-validation.json',result)]:
        (HERE/name).write_text(json.dumps(data,indent=2)+'\n')
    (HERE/'numeric-build.json').write_text(json.dumps(dict(argv=args,wait=r.returncode,library=dict(bytes=binary.stat().st_size,sha256=sha(binary.read_bytes()))),indent=2)+'\n')
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
