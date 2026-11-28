"""Create read-only WinPE media for synthetic DDI and real GDI resources."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--build',type=Path,required=True);p.add_argument('--revision',choices=('01','02','03','04'),required=True);a=p.parse_args()
    out=HERE/('windows-'+a.revision);out.mkdir(exist_ok=False);media=out/'media';media.mkdir();build=json.loads((a.build/'build-result.json').read_text());assert build['arch']=='x64'
    for name,wanted in build['artifacts'].items():
        data=(a.build/name).read_bytes();assert pin(data)==wanted;(media/name).write_bytes(data)
    fixture=HERE/'original-01/cases.bin';data=fixture.read_bytes();assert hashlib.sha256(data).hexdigest()=='31d76c3047847c5c3a76ccb395983903312d8ac1f332ff605c56805312e9721b'
    (media/'cases.bin').write_bytes(data);guest='X:\\m1136-print-ddi-'+a.revision
    lines=['@echo off','if exist '+guest+'\\nul exit /b 90','md '+guest,'if errorlevel 1 exit /b 91','ver > '+guest+'\\runtime.txt',
        '"%~dp0m1136_print_ddi_test.exe" > '+guest+'\\client.txt 2>&1','echo DDI_EXIT=%errorlevel% >> '+guest+'\\runtime.txt',
        'type '+guest+'\\runtime.txt','type '+guest+'\\client.txt']
    (media/'go.cmd').write_bytes(('\r\n'.join(lines)+'\r\n').encode('ascii'))
    iso=out/'print-ddi.iso';r=subprocess.run(['/usr/bin/hdiutil','makehybrid','-iso','-joliet','-iso-volume-name','M1136DDI','-joliet-volume-name','M1136DDI','-o',str(iso),str(media)],capture_output=True,timeout=60)
    (out/'make.stdout').write_bytes(r.stdout);(out/'make.stderr').write_bytes(r.stderr);assert not r.returncode,r.stderr
    result=dict(ISO=str(iso),ISO_pin=pin(iso.read_bytes()),files={p.name:pin(p.read_bytes()) for p in media.iterdir()},guest_directory=guest,
        original_DLLs_included=False,driver_installation=False,spooler_jobs=False,registered_HDEV=False,real_GDI_hatch_resources=True)
    (out/'media.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(ISO=str(iso),files=list(result['files']))))


if __name__=='__main__':main()
