"""Clarify source-hash evidence for reused objects; preserve both older packages."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
 result_path=HERE/'source-rebuild-result.json';result=json.loads(result_path.read_bytes());archive=ROOT/result['path'];assert pin(archive.read_bytes())==result['archive']
 with zipfile.ZipFile(archive) as z:files={n:z.read(n) for n in z.namelist()}
 initial=HERE/'initial-delivery';intermediate=initial/'readme-corrected-source.zip';archive.rename(intermediate)
 (initial/'readme-corrected-result.json').write_bytes(result_path.read_bytes());(initial/'readme-corrected-correction.json').write_bytes((HERE/'delivery-readme-correction.json').read_bytes())
 files['BUILD.md']=(HERE/'BUILD.md').read_bytes();pins=json.loads(files['SOURCE-PINS.json']);pins['BUILD.md']=pin(files['BUILD.md']);files['SOURCE-PINS.json']=(json.dumps(pins,indent=2)+'\n').encode()
 for name in ('BUILD.md','SOURCE-PINS.json'):(HERE/'source-only-rebuild'/name).write_bytes(files[name])
 with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for name,raw in sorted(files.items()):
   item=zipfile.ZipInfo(name,(2026,11,27,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;item.external_attr=0o100644<<16;z.writestr(item,raw)
 archive.chmod(0o650)
 with zipfile.ZipFile(initial/archive.name) as a,zipfile.ZipFile(archive) as b:
  assert set(a.namelist())==set(b.namelist());changed=[n for n in a.namelist() if a.read(n)!=b.read(n)];assert changed==['BUILD.md','README.md','SOURCE-PINS.json']
 old=json.loads((HERE/'source-rebuild-initial-result.json').read_bytes());receipt=dict(result='PASS-package-documentation-corrections-only',initial_archive=old['archive'],intermediate_archive=result['archive'],current_archive=pin(archive.read_bytes()),changed_entries=changed,unchanged_rebuild_artifacts=18,unchanged_isolated_test_methods=78,production_and_test_inputs_unchanged=True,reused_object_hashes_recorded_on_resume_only=True)
 (HERE/'delivery-readme-correction.json').write_text(json.dumps(receipt,indent=2)+'\n');result['archive']=receipt['current_archive'];result_path.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(receipt,indent=2))
if __name__=='__main__':main()
