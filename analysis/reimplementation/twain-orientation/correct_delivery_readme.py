"""Correct a stale package scope sentence without repeating unchanged builds."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
 result_path=HERE/'source-rebuild-result.json';old=json.loads(result_path.read_bytes());archive=ROOT/old['path'];assert pin(archive.read_bytes())==old['archive']
 with zipfile.ZipFile(archive) as z:files={n:z.read(n) for n in z.namelist()}
 old_readme=files['README.md'];assert b'Original full tabs, rotation/mirror,' in old_readme
 initial=HERE/'initial-delivery';initial.mkdir(mode=0o700);archive.rename(initial/archive.name)
 (HERE/'source-rebuild-initial-result.json').write_bytes(result_path.read_bytes())
 files['README.md']=b'Bound modeless settings, full-bed preview acquisition, independent images and Accept/Cancel. Read BUILD.md. Quarter-turn/mirror transforms, aspect constraints and physical selection fields are connected. Original full tabs and ordered editing, unedited originals with live edits, output dimensions/scaling, native Windows/physical scans and full driver acceptance remain open.\n'
 assert files['README.md'] in (HERE/'delivery.py').read_bytes().replace(b'\\n',b'\n')
 pins=json.loads(files['SOURCE-PINS.json']);pins['README.md']=pin(files['README.md']);files['SOURCE-PINS.json']=(json.dumps(pins,indent=2)+'\n').encode()
 source=HERE/'source-only-rebuild'
 for name in ('README.md','SOURCE-PINS.json'):
  path=source/name;before=path.read_bytes();(initial/('source-only-'+name)).write_bytes(before);path.write_bytes(files[name])
 with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for name,raw in sorted(files.items()):
   item=zipfile.ZipInfo(name,(2026,11,27,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;item.external_attr=0o100644<<16;z.writestr(item,raw)
 archive.chmod(0o650)
 with zipfile.ZipFile(initial/archive.name) as a,zipfile.ZipFile(archive) as b:
  assert set(a.namelist())==set(b.namelist());changed=[n for n in a.namelist() if a.read(n)!=b.read(n)];assert changed==['README.md','SOURCE-PINS.json']
 receipt=dict(result='PASS-package-documentation-correction-only',initial_archive=old['archive'],current_archive=pin(archive.read_bytes()),changed_entries=changed,unchanged_rebuild_artifacts=18,unchanged_isolated_test_methods=78,production_and_test_inputs_unchanged=True)
 (HERE/'delivery-readme-correction.json').write_text(json.dumps(receipt,indent=2)+'\n')
 old['archive']=receipt['current_archive'];old['documentation_correction']='analysis/reimplementation/twain-orientation/delivery-readme-correction.json';result_path.write_text(json.dumps(old,indent=2)+'\n');print(json.dumps(receipt,indent=2))
if __name__=='__main__':main()
