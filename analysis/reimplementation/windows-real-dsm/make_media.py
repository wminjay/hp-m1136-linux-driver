"""Prepare a private official-DSM WinPE test; discovery staging is RAM-only."""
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
    parser.add_argument('--dsm',type=Path,required=True)
    parser.add_argument('--revision',choices=tuple('r'+str(i) for i in range(1,20)),required=True)
    args=parser.parse_args();cache=args.dsm.absolute().parent.parent
    work=cache/('run-'+args.revision);work.mkdir(mode=0o700,exist_ok=False)
    media=work/'media';media.mkdir(mode=0o700);(media/'payload').mkdir()
    files={};build=json.loads((args.build/'build-result.json').read_text())
    assert build['arch']=='x64' and build['DSM_implementation']=='external-official-DSM-required'
    for name,wanted in build['artifacts'].items():
        data=(args.build/name).read_bytes();assert pin(data)==wanted
        (media/'payload'/name).write_bytes(data);files['payload/'+name]=wanted
    data=args.dsm.read_bytes();official=json.loads((cache/'extraction.json').read_text())['64']
    assert pin(data)=={k:official[k] for k in ('bytes','sha256')}
    (media/'payload/TWAINDSM.DLL').write_bytes(data);files['payload/TWAINDSM.DLL']=pin(data)
    data=(cache/'license.txt').read_bytes();(media/'DSM-LICENSE.txt').write_bytes(data);files['DSM-LICENSE.txt']=pin(data)
    guest='X:\\m1136-dsm-'+args.revision
    source='X:\\Windows\\twain_64\\m1136-dsm-'+args.revision
    lines=['@echo off','if exist '+guest+'\\nul exit /b 90','if exist '+source+'\\nul exit /b 91',
        'md '+guest,'if errorlevel 1 exit /b 92',
        'copy "%~dp0payload\\m1136_real_dsm_test.exe" "'+guest+'\\" > "'+guest+'\\copy.txt"',
        'if errorlevel 1 exit /b 93','copy "%~dp0payload\\TWAINDSM.DLL" "'+guest+'\\" >> "'+guest+'\\copy.txt"',
        'if errorlevel 1 exit /b 94','if not exist X:\\Windows\\twain_64\\nul md X:\\Windows\\twain_64',
        'md '+source,'if errorlevel 1 exit /b 95',
        'copy "%~dp0payload\\m1136_native_pipeline_lab.ds" "'+source+'\\" >> "'+guest+'\\copy.txt"',
        'if errorlevel 1 exit /b 96','set "M1136_LAB_DS='+source+'\\m1136_native_pipeline_lab.ds"',
        'set "TWAINDSM_LOG='+guest+'\\dsm.log"','pushd '+guest,'ver > runtime.txt',
        'm1136_real_dsm_test.exe > client.txt 2>&1','echo DSM_EXIT=%errorlevel% >> runtime.txt','popd',
        'move "'+source+'\\m1136_native_pipeline_lab.ds" "'+guest+'\\retired-source.ds" > "'+guest+'\\retire.txt"',
        'echo RETIRE_EXIT=%errorlevel% >> "'+guest+'\\runtime.txt"','rd "'+source+'"',
        'echo EMPTY_DIR_EXIT=%errorlevel% >> "'+guest+'\\runtime.txt"',
        'type "'+guest+'\\runtime.txt"','type "'+guest+'\\client.txt"']
    data=('\r\n'.join(lines)+'\r\n').encode('ascii');(media/'go.cmd').write_bytes(data);files['go.cmd']=pin(data)
    iso=work/'real-dsm.iso'
    r=subprocess.run(['/usr/bin/hdiutil','makehybrid','-iso','-joliet','-iso-volume-name','M1136DSM',
        '-joliet-volume-name','M1136DSM','-o',str(iso),str(media)],capture_output=True,timeout=60)
    (work/'make.stdout').write_bytes(r.stdout);(work/'make.stderr').write_bytes(r.stderr)
    assert not r.returncode,r.stderr.decode()
    result=dict(ISO=str(iso),ISO_pin=pin(iso.read_bytes()),files=files,guest_directory=guest,
        discovery_directory=source,official_DSM=official,source_build=str(args.build),real_USB=False,
        PnP_installation=False,Windows_installation=False,DSM_system_replacement=False)
    (HERE/('media-'+args.revision+'.json')).write_text(json.dumps(result,indent=2)+'\n')
    (HERE/('go-'+args.revision+'.cmd')).write_bytes((media/'go.cmd').read_bytes())
    print(json.dumps(dict(ISO=str(iso),ISO_pin=result['ISO_pin'])))


if __name__=='__main__':
    main()
