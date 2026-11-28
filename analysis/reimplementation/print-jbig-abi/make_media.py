"""Create a read-only synthetic WinPE test ISO for both printing interfaces."""
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    work=HERE/'windows-run-01';work.mkdir(exist_ok=False);media=work/'media';media.mkdir()
    for profile,fixture in (('stream','host-05'),('job','job-regression-02')):
        dest=media/profile;dest.mkdir();source=HERE/(profile+'-x64-final')
        build=json.loads((source/'build-result.json').read_text())
        for name,wanted in build['artifacts'].items():
            data=(source/name).read_bytes();assert pin(data)==wanted;(dest/name).write_bytes(data)
        (dest/'cases.bin').write_bytes((HERE/fixture/'cases.bin').read_bytes())
    guest='X:\\m1136-jba-r1'
    lines=['@echo off','if exist '+guest+'\\nul exit /b 90','md '+guest,'if errorlevel 1 exit /b 91',
        'ver > '+guest+'\\runtime.txt','"%~dp0stream\\m1136_jbig_test.exe" > '+guest+'\\stream.txt 2>&1',
        'echo STREAM_EXIT=%errorlevel% >> '+guest+'\\runtime.txt',
        '"%~dp0job\\m1136_print_job_test.exe" > '+guest+'\\job.txt 2>&1',
        'echo JOB_EXIT=%errorlevel% >> '+guest+'\\runtime.txt',
        'type '+guest+'\\runtime.txt','type '+guest+'\\stream.txt','type '+guest+'\\job.txt']
    (media/'go.cmd').write_bytes(('\r\n'.join(lines)+'\r\n').encode('ascii'))
    iso=work/'jbig-abi.iso'
    p=subprocess.run(['/usr/bin/hdiutil','makehybrid','-iso','-joliet','-iso-volume-name','M1136JBA',
        '-joliet-volume-name','M1136JBA','-o',str(iso),str(media)],capture_output=True,timeout=60)
    (work/'make.stdout').write_bytes(p.stdout);(work/'make.stderr').write_bytes(p.stderr);assert not p.returncode,p.stderr
    result=dict(ISO=str(iso),ISO_pin=pin(iso.read_bytes()),guest_directory=guest,
        files={str(p.relative_to(media)):pin(p.read_bytes()) for p in media.rglob('*') if p.is_file()},
        synthetic_only=True,printer_IO=False,Windows_installation=False)
    (work/'media.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(ISO=str(iso),ISO_pin=result['ISO_pin'])))


if __name__=='__main__':main()
