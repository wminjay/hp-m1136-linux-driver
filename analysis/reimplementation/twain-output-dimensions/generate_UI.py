"""Original unit/dimension text for the bound window's parameter sweep."""
from pathlib import Path
import hashlib,json,struct,sys,time
from original_dimensions import Original
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from test_capture_win32 import DIMENSION_UI_CASES
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    start=time.monotonic();model=Original();rows=[];wire=bytearray();cache={};text_cache={};snapshots=0
    for case in DIMENSION_UI_CASES:
        edge='-edge-' in case;width,height=(8470,11660) if edge else (2000,3000);pixel={'bw':0,'gray':1,'rgb':2,'indexed':3}[case.split('-')[-1]];out=bytearray()
        for flag in range(8):
            for dpi in (75,100,150,200,300,600,1200,2400,4800,9600,19200):
                for percent in (50,100,150,200,300,400,600):
                    for unit in range(4):
                        key=width,height,dpi,percent,unit,flag&1
                        if key not in cache:
                            fields=model.dimensions(*key);text=[]
                            for offset in (0x120,0x11c,0x128,0x124):
                                kind,raw=fields[offset];fmtkey=kind,raw
                                if fmtkey not in text_cache:text_cache[fmtkey]=model.format(kind,raw)
                                text.append(text_cache[fmtkey])
                            cache[key]=(text[0]+' x '+text[1],text[2]+' x '+text[3])
                        record=struct.pack('<7I',width,height,dpi,percent,unit,flag,pixel)
                        for s in cache[key]:record+=s.encode('utf-16-le')+bytes(128-2*len(s))
                        assert len(record)==284;out.extend(record);snapshots+=1
        rows.append(dict(case=case,snapshots=2464,offset=len(wire),**pin(out)));wire.extend(out)
    (HERE/'UI-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-UI-vectors.bin').write_bytes(wire)
    result=dict(result='ACQUIRED-original-UI-dimension-and-unit-readout-text',cases=len(rows),snapshots=snapshots,vectors=pin(wire),UI_widget_execution=False,original_numeric_slice_and_CRT_executed=True,C_locale=True,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start)
    (HERE/'UI-reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
