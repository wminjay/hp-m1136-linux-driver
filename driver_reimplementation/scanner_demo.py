"""Synthetic offline codec demonstration, not a scan session or device job."""
import hashlib
import json
from .scanner_settings import ScanJobSettings, WiaRequest, reconstruct_wia_settings
from .scanner_wire import MAGIC, WireHeader, ImageDataHeader, Frame, FrameDecoder


def main():
    # Deliberately distinctive opaque fields, NOT a captured device template.
    template = ScanJobSettings.from_wire(bytes(range(100))).with_words(
        {0x50:0,0x54:0,0x58:1500,0x5c:850})
    request = WiaRequest(0,0,1240,1753,150,150,mode=2,source_selector=1)
    settings = reconstruct_wia_settings(template,request)
    pixels = b'abc\xffdef\xfe'  # Synthetic opaque bytes; no image rendering.
    payload = ImageDataHeader((6,0,2,1,3,4)).to_wire()+pixels
    original = Frame(WireHeader((MAGIC,5,0x1234,0,0,len(payload),0,0)),payload)
    raw = original.to_wire(); decoder = FrameDecoder(); decoded=[]
    for n in range(0,len(raw),7):
        decoded += decoder.feed(raw[n:n+7])
    decoder.finish()
    assert decoded == [original]
    assert decoded[0].image().data == pixels
    print(json.dumps({
        'mode':'offline synthetic; NO USB, network, DLL/plugin execution or scan commands',
        'template_origin':'synthetic marker words, NOT captured device defaults',
        'request_validated_for_hardware':False,
        'settings':{'bytes':len(settings.to_wire()),'x_dpi_word':settings.resolution_dpi,
                    'rectangle_order':'top,left,bottom,right; hundredths of an inch',
                    'rectangle':[settings.requested_rect.top,settings.requested_rect.left,
                                 settings.requested_rect.bottom,settings.requested_rect.right],
                    'layout_code':settings.layout_code,'color_flag':settings.color_flag},
        'framing':{'feed_size':7,'decoded_frames':len(decoded),'image_subheader_bytes':24,
                   'opaque_image_bytes':len(pixels),'opaque_image_sha256':hashlib.sha256(pixels).hexdigest(),
                   'bytes_preserved':True,'complete_scan_job_verified':False},
    },indent=2))


if __name__=='__main__':
    main()
