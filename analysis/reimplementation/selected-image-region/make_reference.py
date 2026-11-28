"""Reference first/repeated selection and selected-vs-global Layout queries."""
from pathlib import Path
import hashlib,json,struct,time
from original_selected import Original,base
from original_receiver import Receiver
HERE=Path(__file__).resolve().parent
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    start=time.monotonic();o=Original();receiver=Receiver();rows=[];wire=bytearray();layout_rows=[];layout_wire=bytearray()
    for pixel in range(4):
        for width,height,dpi in ((33,32,150),(1296,9,150),(5,1760,150),(601,9,75),(17,9,300),(7,5,1200)):
            default=(0,0,8500,11690);region=receiver.end_page(width,height,height,dpi,default)['region']
            variants=[(region,0,True,0),(region,1,True,0),((-10,0,40,40),0,True,0),((0,0,0,10),0,True,0),(region,0,False,0),(region,0,True,-1)]
            for raw,flag,controls,index in variants:
                o.initialize(width,height,pixel,dpi,raw,flag,controls);first=o.select(index);second=o.select(index)
                assert first['region']==second['region'] and first['flag']==second['flag'] and first['crop_calls']==second['crop_calls']
                assert second['crop_calls']==int(controls and index!=-1 and not flag)
                rec=struct.pack('<6I4i',first['flag'],first['crop_calls'],0xffffffff if first['crop_result'] is None else first['crop_result'],struct.unpack('<H',o.mu.mem_read(0x1007dbcc,2))[0],first['width'],first['height'],*first['region'])
                row=dict(width=width,height=height,pixel=pixel,dpi=dpi,region=raw,initial_flag=flag,controls=controls,index=index,first=first,repeated=second,pixels=pin(o.source),offset=len(wire),**pin(rec));rows.append(row);wire.extend(rec)
                if controls and index==0 and not flag and first['crop_result']==1:
                    for unit in range(6):
                        for selected_dpi in (75,150,300,1200):
                            out=o.current_layout(unit,selected_dpi);layout_rows.append(dict(region=first['region'],unit=unit,dpi=selected_dpi,parent_case=len(rows)-1,offset=len(layout_wire),**pin(out)));layout_wire.extend(out)
    class CorrectCrop(base.DSCrop):
        def hook(self,m,a,n,c):
            if a==0x10023f80:self.returned();return
            super().hook(m,a,n,c)
    linked=CorrectCrop();old=HERE.parent/'scan-crop';audit=[]
    for r in json.loads((old/'mils-cases.json').read_bytes()):
        linked.source=base.source(r['width'],r['height'],r['pixel'],r['seed']);linked.pixel=r['pixel'];linked.sdk_result=None;linked.sdk.pixels.dpi=r['dpi'];v=linked.crop(r['rect'],r['width'],r['height'],r['dpi'])
        assert json.loads(json.dumps(v))==r['DS_result'],(r,v);out=linked.source if linked.sdk_result is None else linked.sdk_result[1]
        raw=(old/'original-mils-vectors.bin').read_bytes()[r['offset']:r['offset']+r['bytes']]
        if v['accepted']:assert raw[56:]==out
        audit.append(dict(DS_result=v,pixels_unchanged_from_frozen_reference=True))
    for label,items,data in (('selection',rows,wire),('layout',layout_rows,layout_wire)):
        (HERE/(label+'-cases.json')).write_text(json.dumps(items,separators=(',',':'))+'\n');(HERE/('original-'+label+'-vectors.bin')).write_bytes(data)
    result=dict(result='PASS-original-selected-image-normalization-once-and-selected-Layout',selection_cases=len(rows),layout_cases=len(layout_rows),selection=pin(wire),layout=pin(layout_wire),previous_mils_cases_rechecked_with_correct_cdecl_cleanup=len(audit),DS_sha256=o.sha,actual_selected_lookup_crop_normalization_once_flag_and_Layout=True,SDK_resident_allocator_CRT_and_OS_window_control_edit_readers_preview_copy_apply_boundaries_are_fixtures=True,original_full_UI_and_multi_image_lifecycle_verified=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start)
    (HERE/'reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
