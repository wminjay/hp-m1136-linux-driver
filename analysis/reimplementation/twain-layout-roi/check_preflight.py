"""Supplemental real preview rejection test, separate from packaged119 tests."""
from pathlib import Path
import hashlib,json,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from test_capture_win32 import STEMS
def main():
    native=ROOT/'driver_reimplementation/native';rows=[]
    names=[str((native/(s+'.c')).relative_to(ROOT)) for s in STEMS]+['test_capture_win32.c','test_capture_roi_vectors.h','test_capture_size_vectors.h',str((HERE/'test_preview_preserved.c').relative_to(ROOT)),str((HERE/'preflight-layout.h').relative_to(ROOT))]
    pins={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in names}
    for label,flags in (('O2',['-O2']),('ASan-UBSan',['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])):
        binary=HERE/('preview-preserved-final-'+label);args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-DSW_TEST_API',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(HERE/'test_preview_preserved.c'),'-o',str(binary)]
        r=subprocess.run(args,capture_output=True,timeout=60);assert not r.returncode and not r.stderr,r.stderr
        r=subprocess.run([str(binary)],capture_output=True,timeout=60)
        assert not r.returncode and r.stdout==b'unsupported negative endpoint preserves the live preview before acquisition; synthetic only\n' and not r.stderr,(r.returncode,r.stdout,r.stderr)
        rows.append(dict(optimization=label,wait=r.returncode,sha256=hashlib.sha256(binary.read_bytes()).hexdigest()))
    assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h for n,h in pins.items())
    result=dict(result='PASS-live-preview-preserved-on-unsupported-raw-ROI',methods=2,source_pins=pins,rows=rows,USB_opened=False,Windows_execution=False,driver_complete=False)
    (HERE/'preflight-host-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='source_pins'},indent=2))
if __name__=='__main__':main()
