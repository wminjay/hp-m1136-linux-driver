"""Validate and seal the component increment; keep the whole-driver goal open."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def read(p):
    return json.loads(p.read_bytes())


def pin(raw):
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--seal", action="store_true")
    seal = args.parse_args().seal
    assert not (HERE/"evidence-pins.json").exists(), "sealed stage is immutable"
    baseline = read(HERE/"baseline.json")
    assert len(baseline["sources"]) == 765 and baseline["baseline_copy_completed_before_source_edits"]
    for n, sha in baseline["sources"].items():
        assert pin((HERE/"before"/n).read_bytes())["sha256"] == sha, n
    prior = HERE.parent/"scan-live-provider"
    previous = read(prior/"evidence-pins.json")
    assert len(previous) == 3427
    for n, v in previous.items():
        assert pin((prior/n).read_bytes()) == v, n
    reference = read(HERE/"reference.json")
    assert (reference["scalar_cases"], reference["selection_cases"], reference["sequential_edits"]) == (1512, 144, 5)
    assert pin((HERE/"original-vectors.bin").read_bytes()) == reference["data"]
    assert pin((ROOT/"extracted/catalog/English/ScanDriver/M1130.ds").read_bytes()) == reference["DS"]
    assert len(read(HERE/"cases.json")) == 1512 and len(read(HERE/"selection.json")) == 144
    assert len(read(HERE/"selection-edit-chain.json")) == 5
    assert not (HERE/"host.stdout").read_bytes()
    assert b"Ran 6 tests" in (HERE/"host.stderr").read_bytes() and (HERE/"host.stderr").read_bytes().endswith(b"\nOK\n")
    current_c = pin((ROOT/"driver_reimplementation/native/scan_image_edits.c").read_bytes())["sha256"]
    key = "driver_reimplementation/native/scan_image_edits.c"
    pe_path = next(p for p in HERE.glob("PE-*/result.json") if read(p)["source_pins"][key] == current_c)
    pe = read(pe_path)
    assert pe["calls"] == 4332 and len(pe["rows"]) == 2
    assert all(not c["wait"] for c in pe["commands"])
    for n, sha in pe["source_pins"].items():
        assert pin((ROOT/n).read_bytes())["sha256"] == sha, n
    for row in pe["rows"]:
        assert pin((pe_path.parent/row["arch"]/"image_edits_private.dll").read_bytes()) == row["DLL"]
    pi_path = next(p for p in HERE.glob("pi-*/result.json") if read(p)["files"][key]["sha256"] == current_c)
    pi = read(pi_path)
    assert read(pi_path.parent/"ssh-result.json")["ssh_wait"] == 0
    assert not (pi_path.parent/"ssh.stderr").read_bytes()
    assert len(pi["commands"]) == 10 and len(pi["artifacts"]) == 2
    assert all(not c["wait"] and not c["stderr"]["bytes"] for c in pi["commands"])
    for n, v in pi["files"].items():
        assert pin((pi_path.parent/"sources"/n).read_bytes()) == v, n
        if (ROOT/n).is_file():
            assert pin((ROOT/n).read_bytes()) == v, n
    for n, v in pi["artifacts"].items():
        assert pin((pi_path.parent/"binaries"/n).read_bytes()) == v
    package_path = next(HERE.glob("source-*/result.json"))
    package = read(package_path)
    assert package["files"] == 19 and package["isolated_methods"] == 2 and package["PE_byte_identical"]
    assert pin((ROOT/package["path"]).read_bytes()) == package["archive"]
    assert all(not c["wait"] for c in package["commands"])
    with zipfile.ZipFile(ROOT/package["path"]) as z:
        manifest = json.loads(z.read("SOURCE-PINS.json"))
        assert len(z.namelist()) == 19 and len(manifest) == 18
        for n, v in manifest.items():
            assert pin(z.read(n)) == v == pin((package_path.parent/"source-only"/n).read_bytes()), n
            if n not in ("COPYING", "BUILD.md", "README.md") and (ROOT/n).is_file():
                assert pin((ROOT/n).read_bytes()) == v, n
        assert z.read("BUILD.md") == (HERE/"BUILD.md").read_bytes()
    gates = read(HERE/"remaining-gates.json")
    assert gates["per_image_scalar_routing_component_implemented"] and not gates["multi_image_UI_connected"] and not gates["driver_complete"]
    names = set(baseline["sources"])
    names.update("driver_reimplementation/native/"+n for n in ("scan_image_edits.c", "scan_image_edits.h"))
    names.update(("test_scan_image_edits.c", "test_scan_image_edits.py"))
    names.update(str(p.relative_to(ROOT)) for p in HERE.iterdir() if p.suffix in (".py", ".md") and p.is_file())
    names.update("analysis/reimplementation/scan-image-edits/"+n for n in (
        "cases.json", "original-vectors.bin", "selection.json", "selection-edit-chain.json", "reference.json", "remaining-gates.json"))
    current = {n: pin((ROOT/n).read_bytes())["sha256"] for n in sorted(names)}
    changed = {n for n in baseline["sources"] if current[n] != baseline["sources"][n]}
    assert changed == {"GOAL.md", "analysis/full-driver/REIMPLEMENTATION-MATRIX.md"}, changed
    for n in changed | (names-set(baseline["sources"])):
        p = HERE/"tested-revision"/n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((ROOT/n).read_bytes())
    (HERE/"current-source-pins.json").write_text(json.dumps(current, indent=2)+"\n")
    result = dict(result="PASS-per-image-scalar-and-navigation-component-NOT-full-UI-or-driver",
                  previous_goal_turn_classification="no progress: Git status answer only",
                  current_goal_turn_classification="progress", baseline_sources=765, current_sources=len(current),
                  previous_sealed_evidence_preserved=3427, original_scalar_cases=1512,
                  original_scroll_cases=144, original_sequential_edits=5, host_methods=6,
                  PE_calls=4332, PE_DLLs=2, Pi_commands=10, Pi_ELFs=2, Pi_ssh_wait=0,
                  PE_result=str(pe_path.relative_to(ROOT)), Pi_result=str(pi_path.relative_to(ROOT)),
                  source_package=package, module_frontend_connected=False,
                  existing_NoUI_Accept_stream_changed=False, Windows_execution=False,
                  USB_opened=False, scanner_START=False, driver_complete=False,
                  all_owned_validation_jobs_terminal=True, sealed=seal)
    if seal:
        result["implementation_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    (HERE/"checkpoint.json").write_text(json.dumps(result, indent=2)+"\n")
    if seal:
        evidence = {str(p.relative_to(HERE)): pin(p.read_bytes()) for p in sorted(HERE.rglob("*"))
                    if p.is_file() and "__pycache__" not in p.parts and p.name != "evidence-pins.json"}
        (HERE/"evidence-pins.json").write_text(json.dumps(evidence, indent=2)+"\n")
        assert all(pin((HERE/n).read_bytes()) == v for n, v in evidence.items())
        result["sealed_evidence_files"] = len(evidence)
    print(json.dumps({k: v for k, v in result.items() if k != "source_package"}, indent=2))


if __name__ == "__main__":
    main()
