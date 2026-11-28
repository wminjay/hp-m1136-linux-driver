"""Compare independent per-image routing with original actual wrapper output."""
from pathlib import Path
import hashlib
import json
import shutil
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
HERE = ROOT / "analysis/reimplementation/scan-image-edits"
MESSAGE = b"PASS per-image edit routing ownership, budgets and atomicity; synthetic only\n"


def corpus():
    rows = json.loads((HERE / "cases.json").read_bytes())
    gold = (HERE / "original-vectors.bin").read_bytes()
    data = bytearray(struct.pack("<II", 0x31454953, len(rows)))
    expected = bytearray()
    for r in rows:
        raw = gold[r["offset"]:r["offset"]+r["bytes"]]
        assert hashlib.sha256(raw).hexdigest() == r["sha256"]
        data.extend(struct.pack("<IiIIi", r["op"], r["current"], r["use_selected"], r["kind"], r["value"]))
        for bank in r["records"]:
            data.extend(struct.pack("<I", len(bank)))
            for kind, value in bank:
                data.extend(struct.pack("<Ii", kind, value))
        expected.extend(raw)
    return bytes(data), bytes(expected)


def scroll_corpus():
    rows = json.loads((HERE / "selection.json").read_bytes())
    data = bytearray(struct.pack("<I", len(rows)))
    expected = bytearray()
    for r in rows:
        data.extend(struct.pack("<iiIiI", r["current"], r["last"], r["code"], r["position"], r["same_control"]))
        o = r["observed"]
        expected.extend(struct.pack("<iiI", o["current"], o["last"], len(o["previews"])))
        assert len(o["previews"]) <= 1
        assert bool(o["fallback"]) != r["same_control"]
        if o["previews"]:
            assert o["previews"] == [r["position"]]
    return bytes(data), bytes(expected)


def chain_corpus():
    rows = json.loads((HERE / "selection-edit-chain.json").read_bytes())
    seed = next(r["records"] for r in json.loads((HERE / "cases.json").read_bytes())
                if r["records"][0] == [[2, 61], [4, -19], [6, 150]])
    data, expected = bytearray(), bytearray()
    def emit(out, bank):
        out.extend(struct.pack("<I", len(bank)))
        for kind, value in bank:
            out.extend(struct.pack("<Ii", kind, value))
    for bank in seed:
        emit(data, bank)
    data.extend(struct.pack("<I", len(rows)))
    for r in rows:
        data.extend(struct.pack("<iIi", r["index"], r["kind"], r["value"]))
        s = r["selection"]
        expected.extend(struct.pack("<iiI", s["current"], s["last"], len(s["previews"])))
        for bank in r["records"]:
            emit(expected, bank)
    return bytes(data), bytes(expected)


class ImageEdits(unittest.TestCase):
    def check(self, flags):
        with tempfile.TemporaryDirectory(prefix="m1136-image-edits-") as tmp:
            native = ROOT / "driver_reimplementation/native"
            binary = Path(tmp) / "test"
            r = subprocess.run([shutil.which("cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                                *flags, "-I"+str(native), str(native / "scan_image_edits.c"),
                                str(native / "scan_image_list.c"),
                                str(ROOT / "test_scan_image_edits.c"), "-o", str(binary)],
                               capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr.decode())
            self.assertFalse(r.stderr)
            for args, data, expected in (([], None, MESSAGE), (["--vectors"], *corpus()),
                                         (["--scrolls"], *scroll_corpus()), (["--chain"], *chain_corpus())):
                r = subprocess.run([str(binary), *args], input=data, capture_output=True, timeout=30)
                self.assertEqual(r.returncode, 0, r.stderr.decode())
                self.assertFalse(r.stderr)
                self.assertEqual(r.stdout, expected)

    def test_optimized(self):
        self.check(["-O2"])

    def test_sanitizers(self):
        self.check(["-O1", "-fsanitize=address,undefined", "-fno-omit-frame-pointer"])


if __name__ == "__main__":
    unittest.main()
