"""Retained-original preview gold from frozen prepass and original edit math."""
import datetime,hashlib,json,secrets,struct,time
from generate_original import Components,HERE,ROOT,pin
def main():
    start=time.monotonic();work=HERE/('preview-reference-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    folder=ROOT/'analysis/reimplementation/twain-edit-order';paths=[folder/'color-cases.json',folder/'original-color-vectors.bin',HERE/'generate_original.py',__import__('pathlib').Path(__file__)]
    pins={str(p.relative_to(ROOT)):pin(p.read_bytes()) for p in paths};source=json.loads(paths[0].read_bytes());wire=paths[1].read_bytes();model=Components();cases=[];vectors=bytearray()
    selected=[r for r in source if r['contrast']==0 and r['w']==3 and r['h']==2 and r['brightness'] in (-683,500)]
    sequences=[[(3,683),(1,1),(10,0),(4,-683),(5,9000)],[(4,-683),(3,683),(1,1),(10,683),(5,-9000)],[(5,9000),(3,-1000),(4,1000),(5,9000),(3,1000)],[(3,0),(10,0)]]
    for index,row in enumerate(selected):
        pre=wire[row['offset']:row['offset']+row['bytes']];assert pin(pre)['sha256']==row['sha256'];pixel,stride,n,count=struct.unpack_from('<4I',pre);palette=pre[16:16+count*4];raw=pre[1040:];assert len(raw)==n
        assert stride==row['w']*(3 if pixel==2 else 1)
        before=[(0,row['invert'])]+[(7+i,v) for i,v in enumerate(row['channels']) if v]
        for sequence,operations in enumerate(sequences):
            contrast=next((v for k,v in operations if k==4 and v),0);kind=3 if row['target']<2 and contrast else pixel
            out,w,h,colors,dpi,geometry=model.apply(raw,row['w'],row['h'],kind,palette,operations);os=w*(3 if kind==2 else 1);gold=struct.pack('<8I',w,h,kind,os,*dpi,len(colors)//4,len(out))+colors+out
            cases.append(dict(source_case=index,source_sha256=row['sha256'],sequence=sequence,w=row['w'],h=row['h'],stride=row['stride'],source=row['source'],target=row['target'],xfer=row['xfer'],brightness=row['brightness'],contrast=contrast,input=row['input'],records=before+operations,offset=len(vectors),**pin(gold)));vectors.extend(gold)
        if (index+1)%24==0:print(json.dumps(dict(source_cases=index+1,total=len(selected),sharp_calls=model.sharp_calls,seconds=round(time.monotonic()-start,2))),flush=True)
    assert all(pin((ROOT/n).read_bytes())==p for n,p in pins.items());(HERE/'preview-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-preview-vectors.bin').write_bytes(vectors)
    result=dict(result='ACQUIRED-frozen-prepass-and-original-ordered-preview-gold',source_cases=len(selected),cases=len(cases),sharp_calls=model.sharp_calls,geometry_calls=model.geo_calls,saturation_calls=model.saturation.calls,vectors=pin(vectors),source_pins=pins,whole_original_Apply_executed=False,preview_master_height_equals_input_height=True,display_resizing_not_included=True,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='source_pins'},indent=2));print(str(work))
if __name__=='__main__':main()
