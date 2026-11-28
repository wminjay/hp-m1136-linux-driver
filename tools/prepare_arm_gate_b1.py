#!/usr/bin/env python3
"""Prepare the fixed compile-only B1 stdin artifact LOCALLY. No SSH or build invocation."""
import argparse
import ast
import base64
import os
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools import print_arm_gate_build_only as b


def prepare(destination):
    sources={}
    for name in b.PINS:
        folder=('driver_reimplementation/licenses' if name.endswith('.txt') else
                'tools' if name.startswith('print_usb_fake.') else 'driver_reimplementation/native')
        sources[name]=base64.b64encode(b.stable_read(ROOT/folder/name,128*1024)).decode('ascii')
    data=b.encode(dict(schema=b.SCHEMA,files=sources));pin=b.digest(data)
    b.decode_bundle(data,pin)
    template=b.stable_read(ROOT/'tools/print_arm_gate_build_only.py',64*1024)
    program=template+b'\nif __name__ == "__main__":\n    build_once('+repr(data).encode('ascii')+b', '+repr(pin).encode('ascii')+b')\n'
    ast.parse(program,feature_version=(3,11))
    os.umask(0o077);destination.mkdir(mode=0o700)
    b.write_new(destination/'sources.json',data);b.write_new(destination/'build-stdin.py',program)
    info=dict(schema=b.SCHEMA,remote_root=str(b.ROOT),files=len(sources),source_pins=b.PINS,bundle_bytes=len(data),
              bundle_sha256=pin,stdin_bytes=len(program),stdin_sha256=b.digest(program),template_sha256=b.digest(template),
              tools=[dict(name=n,argv=a) for n,a in b.recipe()],target_execution_authorized=False,pi_contacted=False)
    b.write_new(destination/'package.json',b.encode(info))
    return info


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('new_directory',type=Path)
    print(b.encode(prepare(p.parse_args().new_directory)).decode(),end='')
