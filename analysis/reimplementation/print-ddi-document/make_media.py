"""Private WinPE synthetic document-model and native PDEV test media."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--build',type=Path,required=True);a=p.parse_args()
    out=HERE/'windows-01';out.mkdir(exist_ok=False);media=out/'media';media.mkdir();build=json.loads((a.build/'build-result.json').read_text());assert build['arch']=='x64'
    for name,wanted in build['artifacts'].items():
        data=(a.build/name).read_bytes();assert pin(data)==wanted;(media/name).write_bytes(data)
    for name,path,wanted in [('cases.bin',HERE.parent/'print-ddi-device/original-01/cases.bin','31d76c3047847c5c3a76ccb395983903312d8ac1f332ff605c56805312e9721b'),
        ('doc-cases.bin',HERE/'original-01/cases.bin','75e628451fafeb3114369e3806119d370f5070bc04e1413ae5d7ab1fb39a6962'),
        ('HPM1210GC.dll',ROOT/'extracted/drv64/HPM1210GC.dll','1f0cdddc4665e6e47003e1135778cef7054ca2ed5942b07fbe0d69dca419d409')]:
        data=path.read_bytes();assert hashlib.sha256(data).hexdigest()==wanted;(media/name).write_bytes(data)
    guest='X:\\m1136-print-document-01'
    lines=['@echo off','if exist '+guest+'\\nul exit /b 90','md '+guest,'if errorlevel 1 exit /b 91',
        'ver > '+guest+'\\runtime.txt','"%~dp0m1136_print_ddi_test.exe" > '+guest+'\\client.txt 2>&1',
        'echo DDI_EXIT=%errorlevel% >> '+guest+'\\runtime.txt','type '+guest+'\\runtime.txt','type '+guest+'\\client.txt']
    (media/'go.cmd').write_bytes(('\r\n'.join(lines)+'\r\n').encode())
    iso=out/'print-document.iso';r=subprocess.run(['/usr/bin/hdiutil','makehybrid','-iso','-joliet','-iso-volume-name','M1136DOC','-joliet-volume-name','M1136DOC','-o',str(iso),str(media)],capture_output=True,timeout=60)
    (out/'make.stdout').write_bytes(r.stdout);(out/'make.stderr').write_bytes(r.stderr);assert not r.returncode,r.stderr
    result=dict(ISO=str(iso),ISO_pin=pin(iso.read_bytes()),files={p.name:pin(p.read_bytes()) for p in media.iterdir()},guest_directory=guest,
        private_original_dependency='HPM1210GC.dll',production_WritePrinter_calls_by_client=False,registered_HDEV=False,spooler_jobs=False,Windows_installation=False)
    (out/'media.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(ISO=str(iso),files=list(result['files']))))


if __name__=='__main__':main()
