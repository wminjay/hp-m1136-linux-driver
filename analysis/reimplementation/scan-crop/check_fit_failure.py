"""Actual zero-sized resample rejection and caller's retained preview cache."""
from pathlib import Path
import importlib.util,json,struct,sys
from original_pixels import Pixels
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'twain-preview-sharpen'))
spec=importlib.util.spec_from_file_location('crop_fit_copy_trace',HERE.parent/'twain-preview-sharpen/trace_copy_preview.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
from unicorn import x86_const as X
class Copy(base.Copy):
    def guard(self,m,address,count,context):
        if address==0x30000130:
            sp=m.reg_read(X.UC_X86_REG_ESP);w,h,flags=struct.unpack('<3I',m.mem_read(sp+4,12));assert flags==4
            self.events.append(dict(call='cache.Size',requested=(w,h),retained_shape=self.cache_shape,result=-11))
            assert not w or not h;self.ret(0xfffffff5,12);return
        super().guard(m,address,count,context)
def main():
    kernel=Pixels();rows=[];copy=Copy();requested=base.fit_module.Fit()
    for sw,sh,cw,ch in ((5,1754,338,258),(1754,5,258,338),(1,65535,1,1),(65535,1,1,1)):
        pixels=bytes((i*37+11)&255 for i in range(sw*sh));kernel.setup(pixels,sw,sh,1);before=bytes(kernel.mu.mem_read(0x20010000,168));dw,dh,_=requested.fit(sw,sh,cw,ch)[0];assert not dw or not dh
        result=kernel.run(0x100364a0,(0x20010000,dw,dh),pop=12)
        assert result==-11 and bytes(kernel.mu.mem_read(0x20010000,168))==before and bytes(kernel.mu.mem_read(0x22000000,len(kernel.input)))==kernel.input
        events=copy.trace(sw,sh,cw,ch,True);assert copy.cache_shape==(sw,sh) and copy.window_shape==(sw,sh)
        rows.append(dict(source=(sw,sh),client=(cw,ch),requested=(dw,dh),original_resample_result=result,source_bitmap_retained=True,events=events))
    result=dict(result='PASS-original-zero-resize-rejection-retains-copied-preview-master',cases=len(rows),kernel_sha256=kernel.sha,rows=rows,actual_ResampleBitmap_DupBitmapNewDim_InitBitmap_and_zero_allocation_rejection=True,actual_CopyBitmapToPreview_Fit_and_preview_Apply_copy_prefix=True,SDK_Copy_Size_and_Window_calls_in_caller_trace_are_explicit_storage_fixtures=True,whole_original_UI_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False)
    (HERE/'fit-failure-reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
