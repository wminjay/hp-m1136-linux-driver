"""Generate synthetic private DEVMODEs and observe the acquired SD32 PDEV."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from original_device import OriginalDevice,SHA

HERE=Path(__file__).resolve().parent


def devmode(index,dpi,flags,selector):
    data=bytearray(220+0x600);struct.pack_into('<HH',data,68,220,0x600);struct.pack_into('<H',data,86,index%7+1)
    private=220;ext=private+0x200
    struct.pack_into('<I',data,private+0x174,0x200);struct.pack_into('<I',data,private+0xa0,flags)
    values={0:0x600,0xb0:3,0x44:selector[0],0x48:selector[1],0x68:selector[2],
        0xfc:210,0x100:297,0x104:64+index%4*32,0x108:48+index%3*16,
        0x10c:200+index,0x110:300+index,0x114:index%9,0x118:index%11,
        0x11c:dpi,0x120:dpi,0x124:dpi,0x128:dpi,0x12c:dpi*1414//1000}
    for offset,value in values.items():struct.pack_into('<I',data,ext+offset,value)
    return bytes(data)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
    records=[];wire=bytearray(b'PDDI01\0\0'+struct.pack('<I',160));index=0
    for dpi in (75,150,300,600,1200):
        for flags in (0,1,0x8000,0x8001):
            for selector in ((1,0,0),(2,0,0),(1,1,0),(1,0,1)):
                for override in (0,1):
                    dm=devmode(index,dpi,flags,selector);model=OriginalDevice(override);r=model.observe(dm)
                    assert r['patterns']==bytes(24)
                    wire.extend(struct.pack('<III',index,override,len(dm)));wire.extend(dm);wire.extend(r['caps']);wire.extend(r['info'])
                    records.append(dict(index=index,override=override,private_flags=flags,selector=selector,dpi=dpi,
                        dm_sha256=hashlib.sha256(dm).hexdigest(),caps_sha256=hashlib.sha256(r['caps']).hexdigest(),
                        devinfo_sha256=hashlib.sha256(r['info']).hexdigest(),calls=r['calls'],API_events=r['API_events']))
                    index+=1
    assert index==160
    (out/'cases.bin').write_bytes(wire)
    result=dict(original_sha256=SHA,cases=index,bytes=len(wire),fixture_sha256=hashlib.sha256(wire).hexdigest(),
        method='bounded-x86-original-SD-PDEV-explicit-API-fixtures-not-Windows-loader',records=records)
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='records'}))
    edges=[]
    for requested in (0,-1):
        dm=bytearray(devmode(0,600,0,(1,0,0)));struct.pack_into('<h',dm,86,requested)
        observed=OriginalDevice().observe(bytes(dm));assert observed['copies']==requested
        edges.append(dict(requested=requested,original_PDEV_returned=True,original_copies=observed['copies'],calls=observed['calls']))
    (out/'copy-edges.json').write_text(json.dumps(edges,indent=2)+'\n')


if __name__=='__main__':main()
