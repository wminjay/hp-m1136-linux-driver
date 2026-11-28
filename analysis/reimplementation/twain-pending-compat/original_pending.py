"""Execute the original DS export and pending consumers with resident fixtures.

The original dispatcher, Count/state decisions, vector flush and active image
retirement execute. MFC/OS/SDK allocation/destruction and worker settlement are
the explicit fixtures inherited from the earlier observation harness.
"""
from pathlib import Path
import hashlib,json,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'scan-pending-transfers'))
from original_entry import Entry

class PendingEntry(Entry):
    def hook(self,m,a,n,c):
        if a==0x1001f1c0:
            m.mem_write(0x1007ecf8,(0x2005f000 if self.active else 0).to_bytes(4,'little'))
        super().hook(m,a,n,c)
    def observe(self,msg,state,count,flag,initial,active):
        self.active=active
        row=self.entry(msg,state,count,flag,initial)
        row.update(active=active,active_after=int.from_bytes(self.mu.mem_read(0x1007ecf8,4),'little'),
                   remaining=self.state()[0],unknown_after=self.mu.mem_read(0x1007dde4,1)[0])
        return row

def main():
    model=PendingEntry()
    rows=[model.observe(msg,state,count,flag,initial,active)
          for msg in (1,7,0x701) for state in (3,4,5,6,7,8)
          for count in (0,1,3) for flag in (0,1)
          for initial in (0,1,42,65535) for active in (0,1)]
    assert len(rows)==864 and all(r['EOJ']=='a5a5a5a5' for r in rows)
    for r in rows:
        if r['msg']==7 and r['state'] in (6,7):
            assert not r['return_code'] and r['next_state']==5 and not r['remaining']
            assert bool(r['active_after'])==bool(r['active']) and r['unknown_after']==r['flag']
        if r['msg']==0x701:
            assert not r['active_after']
            if r['state'] not in (6,7):
                assert r['output_count']==r['input_count'] and r['remaining']==r['queued']
                assert r['return_code']==int(not r['input_count'])
    result=dict(result='PASS-original-full-pending-state-and-caller-Count-matrix',cases=len(rows),
                DS_sha256=model.sha,actual_DS_export_dispatch_and_pending_instructions=True,
                SDK_OS_MFC_and_worker_are_fixtures=True,Windows_execution=False,USB_opened=False,rows=rows)
    (HERE/'original-pending.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
