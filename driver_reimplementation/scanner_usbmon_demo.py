"""Synthetic usbmon selection demo; no device/capture/file I/O."""
import hashlib
import json
from .scanner_usbmon import ABI,Identity,Limits,Stats,SelectiveCapture


def run():
    abi=ABI('little',32,'synthetic-kernel-NOT-Pi')
    ident=Identity('synthetic-epoch','generation-1',1,7,0x03f0,0x042a,'SYNTHETIC-ONLY','/synthetic/1-1.3',
                   configuration=1,scan_interface=2,scan_alternate=0,scan_in=0x85,scan_out=5,packet_size=512,descriptor_sha256='0'*64)
    limits=Limits(16,32768,1024,4,32,1000)
    c=SelectiveCapture(ident,abi,limits,started_ms=0,initial_stats=Stats(0,0))
    def header(event,address,length,cap,flag):
        return abi.layout.pack(1,ord(event),3,0x85,address,1,45,flag,100,0,-115 if event=='S' else 0,
                               length,cap,b'\0'*8,0,0,0,0)
    # Reader can route BEFORE copying a foreign payload, not just filter a log.
    assert c.select(header('C',8,999,999,0),index=1,identity=ident,at_ms=1) is None
    c.feed(header('S',7,512,0,ord('<')),b'',index=2,identity=ident,at_ms=2)
    c.feed(header('C',7,6,6,0),b'abcdef',index=3,identity=ident,at_ms=3)
    summary=c.finish(identity=ident,at_ms=4,final_stats=Stats(0,0))
    encoded=c.export()
    assert summary['observed_records_consistent'] and not summary['capture_complete']
    assert c.scan_chunks()[0].data==b'abcdef'
    return {'scope':'synthetic headers and bytes only; not a live recorder',**summary,
            'observed_chunk_hex':[x.data.hex() for x in c.scan_chunks()],
            'artifact_bytes':len(encoded),'artifact_sha256':hashlib.sha256(encoded).hexdigest()}


if __name__=='__main__': print(json.dumps(run(),indent=2))
