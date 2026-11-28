"""Reuse immutable original branch code with all levels and new ratio inputs."""
from pathlib import Path
import hashlib,importlib.util,json,struct
HERE=Path(__file__).resolve().parent;PREVIOUS=HERE.parent/'twain-edit-pipeline'
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    path=PREVIOUS/'probe_preview_sharp.py';spec=importlib.util.spec_from_file_location('original_preview_level_branch',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    m.main(levels=range(-1000,1001),profiles=((1,65535),(1,4225),(17,47)),output=str(HERE/'all-level-branch.json'))
    report_path=HERE/'all-level-branch.json';report=json.loads(report_path.read_bytes());report.pop('current_full_preview_compensation_implemented',None);report['reference_run_does_not_assess_driver_wiring']=True;report_path.write_text(json.dumps(report,indent=2)+'\n')
    rows=[];wire=bytearray()
    for folder,name in ((PREVIOUS,'preview-sharp-compensation.json'),(PREVIOUS,'preview-sharp-rounding.json'),(HERE,'all-level-branch.json')):
        for r in json.loads((folder/name).read_bytes())['rows']:
            if not r['preview']:continue
            gold=struct.pack('<i',r['effective']);rows.append(dict(level=r['level'],height=r['target_height'],master=r['master_height'] if r['has_master'] else 0,pixel=r['pixel'],offset=len(wire),**pin(gold)));wire.extend(gold)
    (HERE/'level-cases.json').write_text(json.dumps(rows,indent=2)+'\n');(HERE/'original-level-vectors.bin').write_bytes(wire)
    result=dict(result='ACQUIRED-preview-levels-from-actual-Apply-sqrt-ftol',cases=len(rows),levels=2001,vectors=pin(wire),reference_code=pin(path.read_bytes()),whole_Apply_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'level-reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
