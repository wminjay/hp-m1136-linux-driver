"""Decode actual synthetic-API transfer bytes against frozen original pixels."""
from pathlib import Path
import hashlib,io,struct
from PIL import Image
def verify(data,case,xfer,reference):
 expected=reference[case['offset']:case['offset']+case['bytes']];n=case['width']*case['height'];palette=expected[4:4+4*case['count']];cache=expected[2056:3084];indices=expected[3084:3084+n];rgb=expected[3084+n:];assert len(rgb)==3*n;at=0;payload_bytes=0;decoded=0
 for repeat in range(2):
  magic,page,kind,w,h,dpi,size,cache_size=struct.unpack_from('<8I',data,at);at+=32;assert (magic,page,kind,w,h,dpi,cache_size)==(0x31445849,repeat,xfer,case['width'],case['height'],case['dpi'],1028);assert data[at:at+1028]==cache and data[at+1028:at+2056]==cache;at+=2056;payload=data[at:at+size];assert len(payload)==size;at+=size;payload_bytes+=size
  if xfer==2:
   stride=(w+3)&~3;assert len(payload)==stride*h
   assert b''.join(payload[y*stride:y*stride+w] for y in range(h))==indices
   for y in range(h):assert payload[y*stride+w:(y+1)*stride]==b'\xa5'*(stride-w)
  else:
   image=Image.open(io.BytesIO(payload)).convert('RGB');assert image.size==(w,h) and image.tobytes()==rgb;decoded+=1;p=payload[14:] if xfer==1 else payload;assert struct.unpack_from('<III',p)==(40,w,h) and struct.unpack_from('<HHI',p,12)==(1,24 if xfer==1 else 8,0) and struct.unpack_from('<II',p,24)==((dpi*10000+127)//254,)*2
   if not xfer:
    count=struct.unpack_from('<I',p,32)[0];header=40+4*count;stride=(w+3)&~3;assert count==case['count'] and p[40:header]==palette and len(p)==header+stride*h
    actual=b''.join(p[header+(h-1-y)*stride:header+(h-1-y)*stride+w] for y in range(h));assert actual==indices
    for y in range(h):assert not any(p[header+y*stride+w:header+(y+1)*stride])
   else:assert payload[:2]==b'BM' and struct.unpack_from('<I',payload,10)[0]==54 and struct.unpack_from('<I',payload,2)[0]==size
 assert at==len(data);return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),frames=2,transfer_payload_bytes=payload_bytes,independent_images_decoded=decoded,index_bytes_compared=xfer!=1,pre_edit_visible_and_published_caches_compared=True)
