"""Pin and test the current standalone sharpening module, not driver wiring."""
from pathlib import Path
import datetime,hashlib,json,secrets,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from test_scan_sharpen import corpus,MESSAGE
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('module-host-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700);names=['driver_reimplementation/native/'+n for n in ('scan_sharpen.h','scan_sharpen.c','twain_core.h')]+['test_scan_sharpen.c','test_scan_sharpen.py','analysis/reimplementation/twain-sharpen/image-cases.json','analysis/reimplementation/twain-sharpen/original-image-vectors.bin'];pins={n:pin((ROOT/n).read_bytes()) for n in names};commands=[];binaries={};data,expected=corpus();native=ROOT/'driver_reimplementation/native'
    def run(label,argv,data=None):
        r=subprocess.run(argv,input=data,capture_output=True,timeout=45);(work/(label+'.stdout')).write_bytes(r.stdout);(work/(label+'.stderr')).write_bytes(r.stderr);commands.append(dict(label=label,argv=argv,wait=r.returncode,stdout=pin(r.stdout),stderr=pin(r.stderr)));assert not r.returncode and not r.stderr,(label,r.stderr);return r.stdout
    for label,flags in [('optimized',['-O2']),('sanitizers',['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])]:
        binary=work/label;run('compile-'+label,['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(native),str(native/'scan_sharpen.c'),str(ROOT/'test_scan_sharpen.c'),'-o',str(binary)]);assert run(label,[str(binary)])==MESSAGE;assert run(label+'-vectors',[str(binary),'--vectors'],data)==expected;binaries[label]=pin(binary.read_bytes())
    assert all(pin((ROOT/n).read_bytes())==p for n,p in pins.items());result=dict(result='PASS-standalone-sharpen-module-host-optimized-and-sanitizers',source_pins=pins,commands=commands,binaries=binaries,original_image_cases=4128,padded_cases_per_build=12384,in_place_and_disjoint=True,driver_wiring_complete=False,palette_conversion_verified=False,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','binaries')},indent=2));print(str(work))
if __name__=='__main__':main()
