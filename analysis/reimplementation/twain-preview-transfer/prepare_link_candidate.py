"""Prepare a corrected shadow tree while the prior ARM source remains frozen."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.build_capture_win32 import SOURCES

def correct_capture(text):
    old='capture.page_held=1;*page=owner->page;*palette=owner->palette;return 0;'
    assert text.count(old)==1
    return text.replace(old,'capture.page_held=1;copy(page,&owner->page,sizeof(*page));copy(palette,&owner->palette,sizeof(*palette));return 0;')
def correct_ui(text):
    old='    int32_t selected_index,last_selected;\n} view;';assert text.count(old)==1
    text=text.replace(old,'    int32_t selected_index,last_selected;\n    struct tw_source transfer_snapshot; /* Serialized borrowed render metadata. */\n} view;')
    old='struct preview_image *image=item;struct tw_source snapshot;copy(&snapshot,s,sizeof(snapshot));';assert text.count(old)==1
    text=text.replace(old,'struct preview_image *image=item;struct tw_source *snapshot=&view.transfer_snapshot;copy(snapshot,s,sizeof(*snapshot));')
    start=text.index('    struct preview_image *image=item;struct tw_source *snapshot=');end=text.index('    void *taken=NULL;',start)
    part=text[start:end].replace('&snapshot.edits','&snapshot->edits').replace('snapshot.brightness','snapshot->brightness').replace('snapshot.contrast','snapshot->contrast').replace('&snapshot.orientation','&snapshot->orientation').replace('capture_win32_render_retained(&snapshot,','capture_win32_render_retained(snapshot,').replace('snapshot.palette8','snapshot->palette8')
    return text[:start]+part+text[end:]
def main():
    work=HERE/'link-candidate';work.mkdir(mode=0o700);pins={}
    for n in SOURCES:
        src=ROOT/'driver_reimplementation/native'/n;raw=src.read_bytes();pins[n]=hashlib.sha256(raw).hexdigest()
        if n=='scanner_capture_win32.c':raw=correct_capture(raw.decode()).encode()
        if n=='twain_settings_win32.c':raw=correct_ui(raw.decode()).encode()
        p=work/'driver_reimplementation/native'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    p=work/'tools/build_capture_win32.py';p.parent.mkdir();p.write_bytes((ROOT/'tools/build_capture_win32.py').read_bytes())
    (work/'before-pins.json').write_text(json.dumps(pins,indent=2)+'\n');print(work)
if __name__=='__main__':main()
