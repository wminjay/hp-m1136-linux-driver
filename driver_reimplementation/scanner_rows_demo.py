"""Synthetic frame -> row demo; no device, original image or vendor files."""
from dataclasses import asdict
import hashlib
import json
from .scanner_rows import Layout, RowSpec, RowAssembler
from .scanner_wire import MAGIC, WireHeader, ImageDataHeader, ImageBlock, Frame, FrameDecoder


def demonstrate(layout):
    spec=RowSpec(layout,2,3)
    r=bytes((10,40,0xa1,70,100,0xa2))
    g=bytes((20,50,0xb1,80,110,0xb2))
    b=bytes((30,60,0xc1,90,120,0xc2))
    if layout==Layout.GRAY8:
        streams={6:r}
    elif layout==Layout.RGB8_PLANAR:
        streams={5:b,3:r,4:g}
    else:
        streams={10:b[:3]+r[:3]+g[:3]+b[3:]+r[3:]+g[3:]}
    packets=[]
    for code,data in streams.items():
        block=ImageBlock(ImageDataHeader((code,0,0,1,spec.width,spec.stride)),data)
        payload=block.to_payload()
        packets.append(Frame(WireHeader((MAGIC,5,0,0,0,len(payload),0,0)),payload).to_wire())
    wire=b''.join(packets)
    decoder=FrameDecoder(); assembler=RowAssembler(spec,max_pending=64)
    pixels=[]; reconstructed={code:bytearray() for code in streams}
    for offset in range(0,len(wire),7):
        for frame in decoder.feed(wire[offset:offset+7]):
            assembler.push_frame(frame)
            while (row:=assembler.pop_row()) is not None:
                pixels.append(list(row.pixels))
                for source in row.sources:
                    reconstructed[source.format_code].extend(source.data)
    decoder.finish()
    summary=assembler.finish(expected_rows=2)
    expected=[[10,40],[70,100]] if layout==Layout.GRAY8 else [[10,20,30,40,50,60],[70,80,90,100,110,120]]
    if pixels!=expected or any(bytes(reconstructed[code])!=data for code,data in streams.items()):
        raise RuntimeError('Synthetic pixel/source round trip failed')
    return {'profile':layout.value,'summary':asdict(summary),'pixel_rows':pixels,
            'source_bytes_preserved':True,
            'source_sha256_by_format':{str(code):hashlib.sha256(data).hexdigest() for code,data in streams.items()}}


def main():
    result={'scope':'offline synthetic; no USB/network, native driver execution or real scan',
            'image_file_written':False,'end_page_or_end_job_observed':False,
            'profiles':[demonstrate(layout) for layout in Layout]}
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
