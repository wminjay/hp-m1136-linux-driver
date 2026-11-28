"""Make a read-only ISO for the synthetic native pipeline test, not installation."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent


def pin(data):
    return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build',type=Path,required=True)
    parser.add_argument('--revision',choices=tuple('r'+str(i) for i in range(1,20)),required=True)
    args=parser.parse_args()
    work=HERE/('media-'+args.revision);work.mkdir(mode=0o700,exist_ok=False)
    receipt=json.loads((args.build/'build-result.json').read_text())
    assert receipt['arch']=='x64'
    files={}
    for name,wanted in receipt['artifacts'].items():
        data=(args.build/name).read_bytes();assert pin(data)==wanted
        p=work/'payload'/name;p.parent.mkdir(exist_ok=True);p.write_bytes(data);files['payload/'+name]=pin(data)
    guest='X:\\m1136pipe-'+args.revision
    lines=['@echo off','if exist '+guest+'\\nul exit /b 90','md '+guest,
        'if errorlevel 1 exit /b 91','copy "%~dp0payload\\*" "'+guest+'\\" > "'+guest+'\\copy.txt"',
        'if errorlevel 1 exit /b 92','pushd '+guest,'ver > runtime.txt',
        'm1136_native_pipeline_test.exe > pipeline.txt 2>&1',
        'echo PIPELINE_EXIT=%errorlevel% >> runtime.txt','type runtime.txt','type pipeline.txt','popd']
    data=('\r\n'.join(lines)+'\r\n').encode('ascii');(work/'go.cmd').write_bytes(data);files['go.cmd']=pin(data)
    iso=HERE/('pipeline-'+args.revision+'.iso')
    r=subprocess.run(['/usr/bin/hdiutil','makehybrid','-iso','-joliet','-iso-volume-name','M1136PIPE',
        '-joliet-volume-name','M1136PIPE','-o',str(iso),str(work)],capture_output=True,timeout=60)
    (HERE/('media-'+args.revision+'.stdout')).write_bytes(r.stdout)
    (HERE/('media-'+args.revision+'.stderr')).write_bytes(r.stderr)
    assert not r.returncode,r.stderr.decode()
    result=dict(ISO=str(iso),ISO_pin=pin(iso.read_bytes()),files=files,guest_directory=guest,
        source_build=str(args.build),real_USB=False,installation=False)
    (HERE/('media-'+args.revision+'.json')).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))


if __name__=='__main__':
    main()
