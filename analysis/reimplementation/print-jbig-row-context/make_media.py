"""Private, read-only WinPE hash/ABI probe, using the protected caller."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--build',type=Path,required=True)
    p.add_argument('--reference',type=Path,required=True);a=p.parse_args()
    work=HERE/'native-01';work.mkdir(exist_ok=False);media=work/'media';media.mkdir()
    receipt=json.loads((a.build/'build-result.json').read_text());reference=json.loads((a.reference/'validation.json').read_text())
    assert reference['cases']==len(reference['records'])==26
    for name,wanted in receipt['artifacts'].items():
        data=(a.build/name).read_bytes();assert pin(data)==wanted;(media/name).write_bytes(data)
    original=ROOT/'extracted/drv64/HPM1210GC.dll';data=original.read_bytes()
    assert hashlib.sha256(data).hexdigest()=='1f0cdddc4665e6e47003e1135778cef7054ca2ed5942b07fbe0d69dca419d409'
    (media/original.name).write_bytes(data);guest='X:\\m1136-jbig-context-01'
    lines=['@echo off','if exist '+guest+'\\nul exit /b 90','md '+guest,'if errorlevel 1 exit /b 91','ver > '+guest+'\\runtime.txt']
    for index,r in enumerate(reference['records']):
        assert r['index']==index
        lines.extend([f'set M1136_REF_CASE={index}',f'set M1136_REF_HASH={r["SHA256"]}',
            f'"%~dp0m1136_original_jbig_test.exe" > {guest}\\case-{index:02d}.txt 2>&1',
            f'echo CASE_{index:02d}_EXIT=%errorlevel% >> {guest}\\runtime.txt',f'type {guest}\\case-{index:02d}.txt'])
    lines.extend(['set M1136_REF_CASE=','set M1136_REF_HASH=','echo CONTEXT_RUN_COMPLETE'])
    (media/'go.cmd').write_bytes(('\r\n'.join(lines)+'\r\n').encode('ascii'))
    iso=work/'original-context.iso';r=subprocess.run(['/usr/bin/hdiutil','makehybrid','-iso','-joliet','-iso-volume-name','M1136CTX','-joliet-volume-name','M1136CTX','-o',str(iso),str(media)],capture_output=True,timeout=60)
    (work/'make.stdout').write_bytes(r.stdout);(work/'make.stderr').write_bytes(r.stderr);assert not r.returncode,r.stderr
    result=dict(ISO=str(iso),ISO_pin=pin(iso.read_bytes()),files={p.name:pin(p.read_bytes()) for p in media.iterdir()},
        original=dict(path=str(original.relative_to(ROOT)),**pin(data)),guest_directory=guest,
        reference_pin=pin((a.reference/'validation.json').read_bytes()),expected_hashes=[r['SHA256'] for r in reference['records']],
        original_code_patched=False,protected_RBX_caller=True,Windows_installed=False,printer_API_calls_by_client=0)
    (work/'media.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(ISO=str(iso),cases=26)))


if __name__=='__main__':main()
