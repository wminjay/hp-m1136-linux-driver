"""Read-only WinPE media with only independent binaries and synthetic data."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--build',type=Path,required=True);a=p.parse_args();out=HERE/'windows-01';out.mkdir(exist_ok=False);media=out/'media';media.mkdir()
    build=json.loads((a.build/'build-result.json').read_text());assert build['arch']=='x64'
    for name,wanted in build['artifacts'].items():
        data=(a.build/name).read_bytes();assert pin(data)==wanted;(media/name).write_bytes(data)
    data=(HERE/'original-01/cases.bin').read_bytes();assert hashlib.sha256(data).hexdigest()=='0fbc4979d27fab6b43cd3727e354f52cbea4fce0880dcb303964eb4277fd55dc';(media/'cases.bin').write_bytes(data)
    guest='X:\\m1136-zimf-01'
    lines=['@echo off','if exist '+guest+'\\nul exit /b 90','md '+guest,'if errorlevel 1 exit /b 91','ver > '+guest+'\\runtime.txt',
        '"%~dp0m1136_zimf_test.exe" > '+guest+'\\client.txt 2>&1','echo ZIMF_EXIT=%errorlevel% >> '+guest+'\\runtime.txt',
        'type '+guest+'\\runtime.txt','type '+guest+'\\client.txt']
    (media/'go.cmd').write_bytes(('\r\n'.join(lines)+'\r\n').encode());iso=out/'zimf.iso'
    r=subprocess.run(['/usr/bin/hdiutil','makehybrid','-iso','-joliet','-iso-volume-name','M1136ZIMF','-joliet-volume-name','M1136ZIMF','-o',str(iso),str(media)],capture_output=True,timeout=60)
    (out/'make.stdout').write_bytes(r.stdout);(out/'make.stderr').write_bytes(r.stderr);assert not r.returncode,r.stderr
    result=dict(ISO=str(iso),ISO_pin=pin(iso.read_bytes()),files={p.name:pin(p.read_bytes()) for p in media.iterdir()},guest_directory=guest,original_binaries=False,renderer=False,spooler_jobs=False,Windows_installation=False)
    (out/'media.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(ISO=str(iso),files=list(result['files']))))


if __name__=='__main__':main()
