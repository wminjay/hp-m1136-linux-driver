"""Read the original dialog resource and execute actual DDX/rotation entries."""
from pathlib import Path
import hashlib,json,struct
import pefile
from original_size import Original
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def acquire():
    raw=(ROOT/'extracted/catalog/English/ScanDriver/M1130.ds').read_bytes();p=pefile.PE(data=raw)
    resources=[l.data.struct for t in p.DIRECTORY_ENTRY_RESOURCE.entries if t.id==5 for i in t.directory.entries if i.id==1009 for l in i.directory.entries if l.id==1033]
    assert len(resources)==1;d=resources[0];b=p.get_data(d.OffsetToData,d.Size);assert struct.unpack_from('<2H',b)==(1,65535);at=26
    def field():
        nonlocal at
        value=struct.unpack_from('<H',b,at)[0];at+=2
        if not value:return ''
        if value==65535:value=struct.unpack_from('<H',b,at)[0];at+=2;return dict(ordinal=value)
        start=at-2
        while struct.unpack_from('<H',b,at)[0]:at+=2
        at+=2;return b[start:at-2].decode('utf-16-le')
    field();field();field();at+=6;field();items=[]
    for _ in range(struct.unpack_from('<H',b,16)[0]):
        at=(at+3)&~3;_,_,style,x,y,cx,cy,ident=struct.unpack_from('<III4hI',b,at);at+=24;cls=field();caption=field();n=struct.unpack_from('<H',b,at)[0];at+=2+n;items.append(dict(id=ident,style=hex(style),rect=[x,y,cx,cy],cls=cls,caption=caption))
    controls={str(r['id']):r for r in items if r['id'] in (1007,1008,1009,1010)};assert set(controls)=={'1007','1008','1009','1010'}
    assert all((int(r['style'],16)&0x800)==(0 if int(k)<1009 else 0x800) for k,r in controls.items())
    model=Original();rotations=[dict(orientation=n,flag=model.rotation(n),angle=struct.unpack('<i',model.mu.mem_read(0x2001025c,4))[0]) for n in range(8)];rows=[]
    for orientation in (0,1):
        fields=model.logical_dimensions(8500,11690,150,50,2,orientation);rows.append(dict(orientation=orientation,text=[model.format(kind,value) for kind,value in fields]))
    return dict(original_sha256=hashlib.sha256(raw).hexdigest(),dialog_id=1009,language=1033,resource=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()),controls=controls,DDX_actual={str(k):hex(v) for k,v in model.bindings.items()},focus_dispatch_actual={str(k):hex(v) for k,v in model.events.items()},SetRotation_actual=rotations,corrected_points_display=rows,prior_logical_mapping_wrong=True,prior_frozen_evidence_untouched=True,output_fields_readonly=True,full_original_UI_executed=False,driver_complete=False)
if __name__=='__main__':
    result=acquire();path=HERE/'binding-proof.json'
    if path.exists():assert json.loads(path.read_bytes())==result
    else:path.write_text(json.dumps(result,indent=2)+'\n')
    print('PASS-original Size resource/DDX/rotation/focus binding proof')
