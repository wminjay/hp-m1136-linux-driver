#!/usr/bin/env python3
"""Create an additive v2 source-only build/fake archive locally. Never upload.

V1 tools/evidence stay untouched. External archive/manifest pins are integrity
inputs, not user permission. New runner/docs are reviewed by the v2 validator;
the prior driver validation alone does not validate the new packaging code.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tarfile

from print_pi_v2_build_check import (FILES,SCHEMA,BASELINE_SHA,FIXTURE_SHA,FIXTURE_BYTES,
    MANIFEST_SHA,read_regular,digest,require,verify_bundle,save_new)

ROOT=Path(__file__).resolve().parents[1]
BASELINE='analysis/reimplementation/print-usb/parent-rehearsal/20261114-025433-299540/validation.json'
FIXTURE='analysis/reimplementation/print-input/runs/20261109-170518-288152/full-synthetic'
NEW_FILES={'tools/print_pi_v2_build_check.py','BUILD-ONLY.md'}


def prepare(output):
    output=Path(output)
    require(not output.exists() and not output.is_symlink(),'New output directory required')
    baseline_bytes=read_regular(ROOT/BASELINE)
    require(hashlib.sha256(baseline_bytes).hexdigest()==BASELINE_SHA,'Pinned prior validation changed')
    baseline=json.loads(baseline_bytes)
    pins={**baseline['protected_hashes'],**baseline['source_hashes']}
    paths={name:ROOT/name for name in FILES}
    paths['fixtures/offline-synthetic.job']=ROOT/FIXTURE/'offline-only.job'
    paths['fixtures/manifest.json']=ROOT/FIXTURE/'manifest.json'
    paths['BUILD-ONLY.md']=ROOT/'tools/PRINT-PI-V2-BUILD-ONLY.md'
    # Read exactly seventeen known files, never enumerate arbitrary project
    # content. Keep immutable bytes so a later source path change cannot alter
    # archive contents after their checks.
    contents={}
    for name,path in sorted(paths.items()):
        data=read_regular(path);value=hashlib.sha256(data).hexdigest()
        if name=='fixtures/offline-synthetic.job':
            require(value==FIXTURE_SHA and len(data)==FIXTURE_BYTES,'Synthetic job changed')
        elif name=='fixtures/manifest.json':require(value==MANIFEST_SHA,'Synthetic manifest changed')
        elif name not in NEW_FILES:require(value==pins.get(name),'Previously validated source changed: '+name)
        contents[name]=data
    os.umask(0o077);output.mkdir(mode=0o700)
    bundle=output/'bundle';bundle.mkdir(mode=0o700)
    manifest={'schema':SCHEMA,'baseline_sha256':BASELINE_SHA,'purpose':'build-only-and-fake-tests','files':{}}
    for name,data in contents.items():
        path=bundle/name;path.parent.mkdir(parents=True,mode=0o700,exist_ok=True);save_new(path,data)
        manifest['files'][name]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
    manifest_bytes=(json.dumps(manifest,sort_keys=True,indent=2)+'\n').encode()
    save_new(bundle/'manifest.json',manifest_bytes)
    manifest_sha=hashlib.sha256(manifest_bytes).hexdigest();verify_bundle(bundle,manifest_sha)
    archive=output/'print-pi-v2-build-only.tar.gz'
    with tarfile.open(archive,'x:gz') as tf:
        for name in sorted(FILES|{'manifest.json'}):
            data=manifest_bytes if name=='manifest.json' else contents[name]
            import io
            member=tarfile.TarInfo('bundle/'+name);member.mode=0o600;member.size=len(data);member.mtime=0
            tf.addfile(member,io.BytesIO(data))
    with tarfile.open(archive,'r:gz') as tf:
        members=tf.getmembers()
        require(len(members)==len(FILES)+1 and {m.name for m in members}=={'bundle/'+n for n in FILES|{'manifest.json'}},'Wrong archive membership')
        for member in members:
            require(member.isreg() and member.mode==0o600 and member.uid==member.gid==0,'Unexpected archive metadata')
            with tf.extractfile(member) as stream:data=stream.read()
            name=member.name.removeprefix('bundle/')
            require(data==(manifest_bytes if name=='manifest.json' else contents[name]),'Archive content mismatch')
    verify_bundle(bundle,manifest_sha)
    report={'schema':SCHEMA,'bundle':str(bundle),'archive':str(archive),'archive_sha256':digest(archive),
            'archive_bytes':archive.stat().st_size,'manifest_sha256':manifest_sha,'files_in_manifest':len(FILES),
            'baseline':BASELINE,'baseline_sha256':BASELINE_SHA,'builder_sha256':digest(Path(__file__)),
            'pi_contacted':False,'uploaded':False,'new_pi_build_completed':False,'production_executed':False,
            'user_documents_included':False,'mac_parent_controller_included':False,
            'requires_new_permission':'fresh Pi directory, upload/build, audited fake executions only'}
    save_new(output/'bundle-report.json',(json.dumps(report,indent=2)+'\n').encode())
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path)
    print(json.dumps(prepare(parser.parse_args().output),indent=2))


if __name__=='__main__':main()
