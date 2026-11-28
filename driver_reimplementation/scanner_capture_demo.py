"""Real private files from SYNTHETIC data only. Never starts a live capture."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
from .scanner_usbmon import ABI,Identity,Limits,Stats,SelectiveCapture
from .scanner_capture_boundary import IdentityGate,CopiedBatch,BatchAdapter
from .scanner_capture_pipeline import CapturePipeline
from .scanner_capture_store import PrivateJournal,now,inspect_directory


def run(parent):
    abi=ABI('little',32,'synthetic-kernel-NOT-Pi')
    identity=Identity('synthetic-epoch','generation-1',1,7,0x03f0,0x042a,'SYNTHETIC-ONLY','/synthetic/1-1.3',
                      1,2,0,0x85,5,512,'0'*64)
    capture=SelectiveCapture(identity,abi,Limits(16,32768,1024,4,32,1000),started_ms=0,initial_stats=Stats(0,0))
    gate=IdentityGate(identity,devpath='/devices/platform/usb1/1-1.3',initial_sequence=100,max_age_ms=1000)
    witness=gate.confirm(identity,observed_ms=0,now_ms=0)
    adapter=BatchAdapter(capture,gate,clock=lambda:0)
    writer=PrivateJournal(identity,abi,max_bytes=32768,deadline_ms=now()+5000)
    parent_fd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try: writer.create(parent_fd,'synthetic-demo')
    finally: os.close(parent_fd)
    pipeline=CapturePipeline(adapter,writer)
    secret=b'UNRELATED-SYNTHETIC-ETHERNET'
    def header(event,address,length,cap):
        return abi.layout.pack(1,ord(event),3,0x85,address,1,45,ord('<') if event=='S' else 0,
                               100,0,-115 if event=='S' else 0,length,cap,b'\0'*8,0,0,0,0)
    ring=bytearray(); offsets=[]
    for raw,payload in ((header('C',8,len(secret),len(secret)),secret),(header('S',7,512,0),b''),(header('C',7,3,3),b'abc')):
        offsets.append(len(ring)); ring.extend(raw+payload); ring.extend(b'\0'*((-len(ring))%64))
    count=pipeline.process(CopiedBatch(bytes(ring),tuple(offsets)),witness=witness)
    status=pipeline.finish(identity=identity,at_ms=1,final_stats=Stats(0,0),witness=witness)
    pipeline.close_files()
    path=Path(parent)/'synthetic-demo'
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try: verified=inspect_directory(fd)
    finally: os.close(fd)
    data=(path/'events.part').read_bytes(); assert base64.b64encode(secret) not in data
    assert verified['file_consistent'] and not verified['capture_complete'] and count==2
    return {'scope':'synthetic immutable ring + supplied identity witness + REAL private local files; no live sources',
            'selected_records':count,'foreign_payload_persisted':False,'local_batch_acknowledged':adapter.pending is None,
            'kernel_flush_performed':False,'file_sync_facts':status,'closed_after_explicit_cleanup':writer.status()['closed'],
            'inspection':verified,'artifact_sha256':hashlib.sha256(data).hexdigest(),'artifact_bytes':len(data)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-parent',help='Existing owned 0700 test directory; creates only a new synthetic-demo child')
    args=p.parse_args()
    if args.output_parent: result=run(args.output_parent)
    else:
        with tempfile.TemporaryDirectory(prefix='m1136-synthetic-store-demo-') as temp: result=run(temp)
    print(json.dumps(result,indent=2))


if __name__=='__main__': main()
