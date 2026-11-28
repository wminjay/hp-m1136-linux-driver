"""Freeze actual original factor/tolerance/Size dimensions under x87 PC=53."""
from pathlib import Path
import hashlib,json,random,struct
from original_scale import Scale
HERE=Path(__file__).resolve().parent
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def main():
    probe=Scale();cases=[];wire=bytearray();rng=random.Random(1136)
    shapes=((1,1),(1,4),(2,3),(3,2),(13,17),(31,47),(99,101),(255,256),(32767,65535),(65535,1))
    profiles=((75,75),(100,150),(150,100),(150,150),(200,300),(1200,2400),(1200,4800),(1200,9600),(1200,19200),(1000,999),(1000,1001),(32767,32766))
    percents=(1,2,3,7,10,25,33,49,50,51,66,67,99,100,101,125,150,199,200,300,400,600,1000,2147483647)
    inputs=[(*shape,*profile,percent) for shape in shapes for profile in profiles for percent in percents]
    inputs += [(rng.randint(1,65535),rng.randint(1,65535),rng.randint(1,32767),rng.randint(1,32767),rng.randint(1,600)) for _ in range(3000)]
    # Original helper has no dimension bound; keep its 32-bit rounding outputs
    # observable, but require positive signed32 results for our bounded planner.
    for values in inputs:
        if max(values[0],values[1])*values[4]/100*values[3]/values[2]>=2147483647:continue
        actual=probe.extent(*values);gold=struct.pack('<3I',*actual)
        cases.append(dict(width=values[0],height=values[1],source_dpi=values[2],output_dpi=values[3],percent=values[4],resize=actual[0],target_width=actual[1],target_height=actual[2],offset=len(wire),**pin(gold)));wire.extend(gold)
    (HERE/'extent-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-extent-vectors.bin').write_bytes(wire)
    report=dict(result='ACQUIRED-original-ApplyScaling-factor-tolerance-rounding',original_sha256=probe.sha,cases=len(cases),x87_control_word='0x027f',vectors=pin(wire),Size_pixel_processing_executed=False,disk_memory_branch_executed=False,whole_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False)
    (HERE/'extent-reference.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
