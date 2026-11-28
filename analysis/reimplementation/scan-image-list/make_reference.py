"""Original active entries/current index, null images, pop, flush and reset."""
from pathlib import Path
import hashlib,json,random,struct,time
from original_images import Images
HERE=Path(__file__).resolve().parent
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    start=time.monotonic();o=Images();rows=[];wire=bytearray();rng=random.Random(0x1136a22)
    def emit(op,arg=0):
        raw=o.operation(op,arg);rows.append(dict(op=op,arg=arg&0xffffffff,offset=len(wire),**pin(raw)));wire.extend(raw)
    for n in (0,1,2,3,7,16,32,64):
        for pattern in range(3):
            emit(0)
            for i in range(n):emit(1,0 if pattern==1 or pattern==2 and i%3==0 else 0x20050000+i*0x1000)
            for index in (0xffffffff,0,max(0,n-1),n,n+1,0xfffffffe):emit(2,index)
            emit(3)
            if n:
                for selected in (-1,0,n-1):emit(6,selected);emit(2,0xffffffff)
                emit(4);emit(2,0xffffffff)
                for _ in range(n//2):emit(4)
            emit(7 if pattern==2 else 5);emit(2,0xffffffff);emit(4)
    for _ in range(16):
        emit(0)
        for _ in range(128):
            count,current,items=o.state();op=rng.choices((1,2,3,4,5,6),(5,4,2,3,1,2))[0]
            if op==1:
                if count==32:emit(4)
                else:emit(1,0 if rng.randrange(7)==0 else 0x20050000+rng.randrange(64)*0x1000)
            elif op==2:emit(2,rng.choice((0xffffffff,0,count,count+7,max(0,count-1))))
            elif op==6:emit(6,rng.randrange(-1,count) if count else -1)
            else:emit(op)
        emit(5)
    (HERE/'cases.json').write_text(json.dumps(rows,separators=(',',':'))+'\n');(HERE/'original-vectors.bin').write_bytes(wire)
    result=dict(result='PASS-original-scanned-image-list-add-lookup-first-pop-flush',cases=len(rows),vectors=pin(wire),DS_sha256=o.sha,original_insert_fast_path_and_range_erase_calls=o.calls,actual_container_active_entries_count_current_pop_and_flush=True,manual_selected_index_assignment_is_fixture=True,throw_boundary_mapped_to_BADVALUE_not_original_return=True,capacity_reserved_by_fixture=True,locks_logging_bitmap_Free_destructor_CRT_free_and_memmove_s_are_fixtures=True,original_New_Scan_entry_flush_prefix_executed=True,full_original_allocator_multi_image_UI_or_ABI_verified=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start)
    (HERE/'reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
