"""Prepare a private read-only original-codec WinPE probe, no installation."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--build',type=Path,required=True)
    p.add_argument('--revision',choices=('r3',),required=True);a=p.parse_args()
    work=HERE/('native-'+a.revision);work.mkdir(exist_ok=False);media=work/'media';media.mkdir()
    receipt=json.loads((a.build/'build-result.json').read_text())
    for n,wanted in receipt['artifacts'].items():
        data=(a.build/n).read_bytes();assert pin(data)==wanted;(media/n).write_bytes(data)
    original=ROOT/'extracted/drv64/HPM1210GC.dll';data=original.read_bytes()
    assert hashlib.sha256(data).hexdigest()=='1f0cdddc4665e6e47003e1135778cef7054ca2ed5942b07fbe0d69dca419d409'
    (media/'HPM1210GC.dll').write_bytes(data)
    guest='X:\\m1136-jbig-original-'+a.revision
    lines=['@echo off','if exist '+guest+'\\nul exit /b 90','md '+guest,'if errorlevel 1 exit /b 91','ver > '+guest+'\\runtime.txt']
    for index in range(22):
        lines.extend([f'set M1136_REF_CASE={index}',f'"%~dp0m1136_original_jbig_test.exe" > {guest}\\case-{index:02d}.txt 2>&1',
            f'echo CASE_{index:02d}_EXIT=%errorlevel% >> {guest}\\runtime.txt'])
    lines.extend(['set M1136_REF_CASE=','type '+guest+'\\runtime.txt'])
    (media/'go.cmd').write_bytes(('\r\n'.join(lines)+'\r\n').encode('ascii'))
    iso=work/'original-jbig.iso'
    r=subprocess.run(['/usr/bin/hdiutil','makehybrid','-iso','-joliet','-iso-volume-name','M1136REF',
        '-joliet-volume-name','M1136REF','-o',str(iso),str(media)],capture_output=True,timeout=60)
    (work/'make.stdout').write_bytes(r.stdout);(work/'make.stderr').write_bytes(r.stderr);assert not r.returncode,r.stderr
    result=dict(ISO=str(iso),ISO_pin=pin(iso.read_bytes()),original=dict(path=str(original.relative_to(ROOT)),**pin(data)),
        files={p.name:pin(p.read_bytes()) for p in media.iterdir()},guest_directory=guest,
        contains_original_binary=True,original_code_patched=False,Windows_installation=False,system_DLL_replacement=False,printer_API_calls_by_client=0)
    (work/'media.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(ISO=str(iso),original=result['original'])))


if __name__=='__main__':main()
