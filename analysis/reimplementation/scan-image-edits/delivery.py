"""Package and independently rebuild the partial image edit/list component."""
from pathlib import Path
import datetime
import hashlib
import json
import secrets
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(raw):
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def main():
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(3)
    work = HERE/("source-"+stamp)
    work.mkdir(mode=0o700)
    names = ["driver_reimplementation/native/"+n for n in (
        "scan_image_edits.c", "scan_image_edits.h", "scan_image_list.c", "scan_image_list.h",
        "scan_edit_order.h", "twain_core.h")]
    names += ["test_scan_image_edits.c", "test_scan_image_edits.py",
              "analysis/reimplementation/palette-quantize/cpu_indexed.py"]
    names += ["analysis/reimplementation/scan-image-edits/"+n for n in (
        "cases.json", "original-vectors.bin", "selection.json", "selection-edit-chain.json",
        "reference.json", "check_pe.py")]
    files = {n: (ROOT/n).read_bytes() for n in names}
    files["COPYING"] = (ROOT/"driver_reimplementation/licenses/JBIG-GPL-2.0.txt").read_bytes()
    files["BUILD.md"] = (HERE/"BUILD.md").read_bytes()
    files["README.md"] = b"Partial per-image edit routing and selection component. Read BUILD.md. Not connected to the complete multi-image Windows frontend; not a complete driver. Synthetic references only, no commercial binaries or device captures.\n"
    files["SOURCE-PINS.json"] = (json.dumps({n: pin(raw) for n, raw in files.items()}, indent=2)+"\n").encode()
    archive = work/"m1136-image-edits-component-source.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n, raw in sorted(files.items()):
            info = zipfile.ZipInfo(n, (2026, 11, 28, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100600 << 16
            z.writestr(info, raw)
    isolated = work/"source-only"
    isolated.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        z.extractall(isolated)
    commands = []
    for label, args in (
        ("tests", [sys.executable, "-m", "unittest", "-v", "test_scan_image_edits"]),
        ("PE", [sys.executable, "analysis/reimplementation/scan-image-edits/check_pe.py"]),
    ):
        r = subprocess.run(args, cwd=isolated, capture_output=True, timeout=180)
        for n in ("stdout", "stderr"):
            (work/(label+"."+n)).write_bytes(getattr(r, n))
        commands.append(dict(label=label, argv=args, wait=r.returncode))
        assert not r.returncode, (label, r.stderr.decode())
    original = json.loads((next(p for p in HERE.glob("PE-*/result.json")
                                if json.loads(p.read_bytes()).get("source_pins", {}).get(
                                    "driver_reimplementation/native/scan_image_edits.c") ==
                                pin(files["driver_reimplementation/native/scan_image_edits.c"])["sha256"])).read_bytes())
    rebuilt_path = next((isolated/"analysis/reimplementation/scan-image-edits").glob("PE-*/result.json"))
    rebuilt = json.loads(rebuilt_path.read_bytes())
    assert original["source_pins"] == rebuilt["source_pins"] and original["calls"] == rebuilt["calls"] == 4332
    for before, after in zip(original["rows"], rebuilt["rows"]):
        assert before == after
    assert all((isolated/n).read_bytes() == raw for n, raw in files.items())
    assert all((ROOT/n).read_bytes() == files[n] for n in names)
    result = dict(result="PASS-image-edit-component-isolated-source-tests-and-two-identical-PE-rebuilds",
                  path=str(archive.relative_to(ROOT)), archive=pin(archive.read_bytes()), files=len(files),
                  commands=commands, isolated_methods=2, PE_calls=4332, PE_byte_identical=True,
                  Windows_execution=False, frontend_connected=False, driver_complete=False)
    (work/"result.json").write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result, indent=2))
    print(work)


if __name__ == "__main__":
    main()
