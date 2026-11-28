"""Observe original DS pending entry for the retained-preview handoff subset.

Actual export/dispatch/GET/END/RESET/vector flush and retirement instructions
execute. Resident vector/bitmap storage, OS, MFC, SDK destructors and worker
settlement use the previously documented explicit boundaries. This does not
execute original image rendering or a real Windows environment.
"""
from pathlib import Path
import importlib.util,json,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'scan-pending-transfers'))
from original_entry import Entry

def main():
    model=Entry();rows=[]
    for state,count,msg,initial in ((5,0,1,42),(5,3,1,42),(5,3,0x701,0),(5,3,0x701,1),
            (6,3,1,42),(7,2,1,42),(7,0,1,42),(7,2,0x701,42),(7,0,0x701,42),
            (6,3,0x701,42),(6,3,7,42),(7,2,7,42),(5,3,7,42)):
        row=model.entry(msg,state,count,1,initial)
        # EOJ is deliberately untouched even on the invalid Count0 branch.
        assert row['EOJ']=='a5a5a5a5';rows.append(row)
    expected=[(0,0,5),(0,65535,5),(1,0,5),(0,1,6),(0,65535,6),(0,65535,7),
              (0,0,7),(0,2,6),(0,0,6),(0,0,6),(0,0,5),(0,0,5),(1,42,5)]
    assert [(r['return_code'],r['output_count'],r['next_state']) for r in rows]==expected
    result=dict(result='PASS-original-retained-preview-pending-entry-subset',DS_sha256=model.sha,cases=len(rows),
        actual_export_and_pending_instructions=True,SDK_OS_MFC_worker_boundaries_are_fixtures=True,
        original_image_rendering_executed=False,other_abnormal_states_qualified=False,
        Windows_execution=False,USB_opened=False,driver_complete=False,rows=rows)
    (HERE/'original-pending.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
