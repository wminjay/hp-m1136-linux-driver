"""Original no-preview numeric focus/CRT/display values for bound UI wiring."""
from pathlib import Path
import hashlib,importlib.util,json,struct,time
from original_size_ui import Original
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
p=HERE.parent/'twain-size-parser/original_parser.py';s=importlib.util.spec_from_file_location('text_reference',p);text=importlib.util.module_from_spec(s);s.loader.exec_module(text)
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def units(value,n):return value.encode('utf-16-le')+bytes(2*n-2*len(value))
def array(value,n):return '{'+','.join(str(v) for v in struct.unpack('<'+'H'*n,units(value,n)))+'}'
def main():
    start=time.monotonic();o=Original();physical=o.refresh_physical(dpi=300);assert physical==(0x80010008,0xb0a4000b);parser=text.Original();rows=[];wire=bytearray();header=['/* SPDX-License-Identifier: GPL-2.0-or-later */','/* Original focus/CRT/display values; no native Windows execution. */','struct capture_size_vector {const char *name;unsigned orientation,unit,axis,constrain;uint16_t input[2][64];uint32_t region[4];uint16_t field[2][24],output[64];};','static const struct capture_size_vector capture_size_vectors[]={']
    for pixel in ('bw','gray','rgb','indexed'):
        for ori in range(8):
            for unit in range(4):
                for axis in range(2):
                    for lock in range(2):
                        name=f'ui-size-{ori}-{unit}-{axis}-{lock}-{pixel}';initial=o.logical_dimensions(2000,3000,300,100,unit,ori);inputs=[o.format(k,r) for k,r in initial[:2]]
                        inches=(3.5 if ori&1 else 2.5) if not axis else (2.5 if ori&1 else 4.0);value=(inches,inches*2.54,inches*72,inches*300)[unit]
                        inputs[axis]=' \t+'+o.format('float',struct.pack('<d',value))+'e0tail';numbers=[struct.unpack('<d',parser.parse(v))[0] for v in inputs]
                        _,rawratio=o.scaled_ratio(2000,3000,100,ori);ratio=struct.unpack('<d',rawratio)[0]
                        result=o.commit(0,0,0,300,(1000,2000,3000,5000),unit,ori,axis,lock,ratio,*numbers,physical=physical);assert result['accepted']
                        roi=result['rect'];assert min(roi)>=0 and roi[2]<=8500 and roi[3]<=11690
                        fields=o.logical_dimensions(roi[2]-roi[0],roi[3]-roi[1],300,100,unit,ori);strings=[o.format(k,r) for k,r in fields];pair=strings[2]+' x '+strings[3]
                        raw=struct.pack('<4I',*roi)+units(strings[0],24)+units(strings[1],24)+units(pair,64);assert len(raw)==240
                        rows.append(dict(case=name,orientation=ori,unit=unit,axis=axis,constrain=lock,input=inputs,region=roi,selection=strings[:2],output=pair,offset=len(wire),**pin(raw)));wire.extend(raw)
                        header.append('    {'+json.dumps(name)+','+','.join(str(n) for n in (ori,unit,axis,lock))+',{'+array(inputs[0],64)+','+array(inputs[1],64)+'},{'+','.join(str(n) for n in roi)+'},{'+array(strings[0],24)+','+array(strings[1],24)+'},'+array(pair,64)+'},')
    header.append('};');(ROOT/'test_capture_size_vectors.h').write_text('\n'.join(header)+'\n');(HERE/'UI-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-UI-vectors.bin').write_bytes(wire)
    result=dict(result='ACQUIRED-original-no-preview-Size-focus-text-and-display-wiring-reference',cases=len(rows),vectors=pin(wire),original_wtof_focus_numeric_and_display_CRT_executed=True,source_geometry='actual original physical capability refresh, unit0/300dpi/nonlegal; no selected bitmap',physical_TW_FIX32=physical,UI_widget_execution=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start);(HERE/'UI-reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
