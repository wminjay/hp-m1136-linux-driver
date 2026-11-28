"""Versioned cache, native workflow and independent OpenSSL Blowfish oracles."""
from pathlib import Path
import ctypes as c
import random,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
NATIVE=ROOT/'driver_reimplementation/native'
SOURCES=('language_monitor_base.c','language_monitor_win32.c','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_stream_win32.c','language_monitor_end.c','language_monitor_system.c','language_monitor_reply.c','language_monitor_reader.c','language_monitor_workers.c','language_monitor_cache.c','language_monitor_cache_win32.c')
CASES=('invalid','plain','v1','v2','merge','empty-value','malformed','sentinel','unicode-off','mode-disabled','fallback','registry-zero','registry-invalid','registry-size','directory-fail','directory-long','directory-existing','old-directory','version-fallback','empty-port','long-port','printer-long','key-long','key-empty','plaintext-key-ignored','read-fail','read-short','read-over','size-fail','oversize','alloc-fail','write-fail','write-short','write-over','flush-fail','close-fail','profile-fail','convert-fail','replace-fail','replace-moved','move-fail','move-race','delete-fail','free-fail','prune-fail','stage-collision','stage-exhausted','lock-fail','corrupt-v2','small-budget','reentry','worker-store','worker-active-close','worker-init-fail','release-alive','repeat-after-block','worker-fatal','wide-key-truncate','custom-key','codec-arguments')
class Cipher(c.Structure):_fields_=[('p',c.c_uint32*18),('s',c.c_uint32*1024)]
class Codec(c.Structure):_fields_=[('cipher',Cipher),('workspace',c.c_ubyte*4096)]
def openssl():
    names=('/opt/homebrew/opt/openssl@3/lib/libcrypto.dylib','libcrypto.so.3','libcrypto.so')
    for name in names:
        try:d=c.CDLL(name);d.BF_set_key;break
        except (OSError,AttributeError):pass
    else:raise RuntimeError('Independent OpenSSL Blowfish implementation unavailable')
    d.BF_set_key.argtypes=[c.POINTER(Cipher),c.c_int,c.c_void_p];d.BF_set_key.restype=None
    for name in ('BF_encrypt','BF_decrypt'):
        f=getattr(d,name);f.argtypes=[c.POINTER(c.c_uint32),c.POINTER(Cipher)];f.restype=None
    return d
def oracle_key(d,key):
    state=Cipher();d.BF_set_key(c.byref(state),len(key),key);return state
def oracle_block(d,key,left,right,decrypt=False):
    pair=(c.c_uint32*2)(left,right);getattr(d,'BF_decrypt' if decrypt else 'BF_encrypt')(pair,c.byref(key));return pair[0],pair[1]
def oracle_format(d,key,mode,data,decrypt=False):
    if mode==3:return data
    if mode==2:
        output=bytearray(data if decrypt else struct.pack('<I',len(data))+data)
        if not decrypt:output.extend(b'\0'*((-len(output))%8))
        for at in range(0,len(output),8):struct.pack_into('<II',output,at,*oracle_block(d,key,*struct.unpack_from('<II',output,at),decrypt))
        return bytes(output[4:4+struct.unpack_from('<I',output)[0]]) if decrypt else bytes(output)
    output=bytearray();workspace=bytearray(4096)
    for start in range(0,len(data),2048):
        chunk=data[start:start+2048];n=len(chunk);rounded=(n+7)//8*8;workspace[:2048]=b'\0'*2048;workspace[:n]=chunk
        for logical in range(0,rounded,8):
            if not decrypt and logical+8>n:workspace[2*n:2*rounded]=b'\0'*(2*(rounded-n))
            at=logical*2;l=struct.unpack_from('<I',workspace,at)[0];r=struct.unpack_from('<I',workspace,at+8)[0];l,r=oracle_block(d,key,l,r,decrypt);struct.pack_into('<I',workspace,at,l);struct.pack_into('<I',workspace,at+8,r)
        take=n if decrypt else rounded
        if decrypt and n<2048:
            zeros=0
            while zeros<8 and zeros<=n and not workspace[n-zeros]:zeros+=1
            if zeros:take=n+1-zeros
        output.extend(workspace[:take])
    return bytes(output)
def vector_bytes():
    d=openssl();records=[];rng=random.Random(1136)
    for n in range(1,100):
        key=rng.randbytes(n);state=oracle_key(d,key)
        for _ in range(8):
            raw=struct.pack('<II',rng.getrandbits(32),rng.getrandbits(32));encoded=struct.pack('<II',*oracle_block(d,state,*struct.unpack('<II',raw)));records.append((key,0,raw,encoded,raw))
    rng=random.Random(1210)
    for key in (b'Table Rock',b'\0'*8,bytes(range(99))):
        state=oracle_key(d,key)
        for n in (*range(65),2047,2048,2049,2055,2056,4095,4096,4097,8193):
            raw=rng.randbytes(n)
            for mode in (1,2,3):
                encoded=oracle_format(d,state,mode,raw);decoded=oracle_format(d,state,mode,encoded,True);records.append((key,mode,raw,encoded,decoded))
    assert len(records)==1458
    return b'CACHEO1\0'+struct.pack('<I',len(records))+b''.join(struct.pack('<5I',len(key),mode,len(raw),len(encoded),len(decoded))+key+raw+encoded+decoded for key,mode,raw,encoded,decoded in records)
class Native(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-cache-') as name:
            binary=Path(name)/'fixture';cmd=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-pthread','-ffp-contract=off','-I'+str(NATIVE),*flags,*(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_language_monitor_cache.c'),'-o',str(binary)]
            r=subprocess.run(cmd,capture_output=True,timeout=90);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15);self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,(case+' language monitor cache passed; synthetic files only\n').encode())
            vector=Path(name)/'cache-vectors.bin';vector.write_bytes(vector_bytes());r=subprocess.run([str(binary),'oracles',str(vector)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertEqual(r.stdout,b'1458 independent cache vectors passed\n');self.assertFalse(r.stderr)
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
    def library(self,path):
        r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-O2','-shared','-fPIC',str(NATIVE/'language_monitor_cache.c'),'-o',str(path)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());d=c.CDLL(str(path));d.lmc_key.argtypes=[c.POINTER(Codec),c.c_void_p,c.c_uint32];d.lmc_block.argtypes=[c.POINTER(Codec),c.c_void_p,c.c_int]
        for name in ('lmc_encode','lmc_decode'):getattr(d,name).argtypes=[c.POINTER(Codec),c.c_uint32,c.c_void_p,c.c_uint32,c.c_void_p,c.c_uint32,c.POINTER(c.c_uint32)]
        return d
    def test_cipher_oracle(self):
        with tempfile.TemporaryDirectory(prefix='m1136-bf-') as name:
            lib=self.library(Path(name)/'codec.so');other=openssl();rng=random.Random(1136)
            for n in range(1,100):
                key=rng.randbytes(n);ours=Codec();self.assertTrue(lib.lmc_key(c.byref(ours),key,n));reference=oracle_key(other,key);self.assertEqual(bytes(ours.cipher),bytes(reference))
                for _ in range(64):
                    left,right=rng.getrandbits(32),rng.getrandbits(32);pair=(c.c_uint32*2)(left,right);self.assertTrue(lib.lmc_block(c.byref(ours),pair,0));self.assertEqual(tuple(pair),oracle_block(other,reference,left,right));self.assertTrue(lib.lmc_block(c.byref(ours),pair,1));self.assertEqual(tuple(pair),(left,right))
            ours=Codec();self.assertTrue(lib.lmc_key(c.byref(ours),b'\0'*8,8));block=c.create_string_buffer(8);self.assertTrue(lib.lmc_block(c.byref(ours),block,0));self.assertEqual(block.raw,bytes.fromhex('4597f94e78dd9861'))
    def test_format_oracle(self):
        with tempfile.TemporaryDirectory(prefix='m1136-cache-format-') as name:
            lib=self.library(Path(name)/'codec.so');other=openssl();rng=random.Random(1210);keys=(b'Table Rock',b'\0'*8,bytes(range(99)))
            for key in keys:
                ours=Codec();self.assertTrue(lib.lmc_key(c.byref(ours),key,len(key)));reference=oracle_key(other,key)
                for n in (*range(65),2047,2048,2049,2055,2056,4095,4096,4097,8193):
                    raw=rng.randbytes(n)
                    for mode in (1,2,3):
                        out=c.create_string_buffer(n+32);used=c.c_uint32();self.assertTrue(lib.lmc_encode(c.byref(ours),mode,raw,n,out,len(out),c.byref(used)));encoded=out.raw[:used.value];self.assertEqual(encoded,oracle_format(other,reference,mode,raw))
                        plain=c.create_string_buffer(len(encoded)+1);self.assertTrue(lib.lmc_decode(c.byref(ours),mode,encoded,len(encoded),plain,len(plain),c.byref(used)));self.assertEqual(plain.raw[:used.value],oracle_format(other,reference,mode,encoded,True))
                        if mode!=1:self.assertEqual(plain.raw[:used.value],raw)
                        alias=c.create_string_buffer(raw,n+32);self.assertTrue(lib.lmc_encode(c.byref(ours),mode,alias,n,alias,len(alias),c.byref(used)));self.assertEqual(alias.raw[:used.value],encoded)
    def test_names_and_mode(self):
        with tempfile.TemporaryDirectory(prefix='m1136-cache-name-') as name:
            lib=self.library(Path(name)/'codec.so');lib.lmc_mode.argtypes=[c.c_uint32,c.c_int,c.c_uint32];lib.lmc_mode.restype=c.c_uint32
            for fallback in (0,1,2,3,4,0xffffffff):
                for present in (0,1):
                    for value in (0,1,2,3,4,0xffffffff):self.assertEqual(lib.lmc_mode(fallback,present,value),(3 if value==0 else value if value<4 else 0) if present else fallback if fallback<4 else 0)
            lib.lmc_name.argtypes=[c.POINTER(c.c_uint16),c.POINTER(c.c_uint16),c.c_uint32,c.POINTER(c.c_uint32)]
            for raw in ('USB001','LPT1:','X LPT2:','lpt1:','a,b','@%*?[]<>=+\\/|:;" ','设备端口', 'x'*260,'x'*261):
                src=(c.c_uint16*(len(raw)+1))(*map(ord,raw),0);out=(c.c_uint16*261)();needed=c.c_uint32();self.assertTrue(lib.lmc_name(src,out,261,c.byref(needed)));expected=''.join(x for x in raw.split(',')[0] if x not in '@%*?[]<>=+\\/|:;" ')[:260];expected=('A'+expected[1:]) if 'LPT' in expected else expected;self.assertEqual(''.join(chr(out[i]) for i in range(needed.value-1)),expected)
if __name__=='__main__':unittest.main()
