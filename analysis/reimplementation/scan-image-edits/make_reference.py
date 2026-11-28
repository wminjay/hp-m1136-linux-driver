"""Freeze actual original scalar routing and selection observations."""
from pathlib import Path
import hashlib
import json
import random
import struct
import time
from original_image_edits import Original, GETTERS, SETTERS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(raw):
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def emit(records):
    return struct.pack("<I", len(records)) + b"".join(struct.pack("<Ii", *r) for r in records)


def main():
    assert not (HERE / "reference.json").exists(), "do not overwrite frozen references"
    start = time.monotonic()
    original = Original()
    rng = random.Random(11362012)
    rows, wire, scrolls = [], bytearray(), []
    patterns = [
        [[], [], []],
        [[(2, 61), (4, -19), (6, 150)], [(2, -71), (7, 13)], [(2, 29), (8, -17)]],
        [[(2, 0), (2, 23), (4, 61), (2, -37)],
         [(3, 91), (2, 0), (2, 79), (3, -11)],
         [(9, -87), (6, 100), (6, 200), (9, 42)]],
    ]
    patterns += [[[ (rng.randrange(11), rng.randrange(-1000, 1001))
                    for _ in range(n)] for n in (15, 19, 23)] for _ in range(3)]
    for records in patterns:
        for current in (-1, 0, 1):
            for selected in (0, 1):
                for kind in GETTERS:
                    original.initialize_edits(records, current, selected)
                    value = original.getter(kind)
                    result = struct.pack("<i", value) + b"".join(emit(r) for r in original.records())
                    rows.append(dict(op=0, records=records, current=current, use_selected=selected,
                                     kind=kind, value=0, offset=len(wire), **pin(result)))
                    wire.extend(result)
                for kind in SETTERS:
                    for value in (0, -1000, 683, -2147483648, 2147483647):
                        original.initialize_edits(records, current, selected)
                        original.setter(kind, value)
                        result = struct.pack("<i", 0) + b"".join(emit(r) for r in original.records())
                        rows.append(dict(op=1, records=records, current=current, use_selected=selected,
                                         kind=kind, value=value, offset=len(wire), **pin(result)))
                        wire.extend(result)
    # Real OnHScroll instruction path; SetupSelectedImagePreview itself is an
    # explicitly recorded boundary here. It has separate crop/UI references.
    for current in (-1, 0, 1):
        for last in (-1, 0, 1):
            for position in (0, 1):
                for code in (0, 1, 5, 8):
                    for same in (False, True):
                        original.initialize_edits(patterns[1], current, 1, last)
                        output = original.scroll(code, position, same)
                        assert original.records() == patterns[1]
                        scrolls.append(dict(current=current, last=last, code=code,
                                            position=position, same_control=same, observed=output))
    # Successive edits with real selection between them: this is not merely a
    # collection of independently seeded getters. Other image records survive.
    original.initialize_edits(patterns[1], 0, 1, 0)
    chain = []
    for index, kind, value in ((0, 2, 13), (1, 4, -57), (0, 7, 683), (1, 2, 0), (0, 4, 0)):
        selection = original.scroll(8, index)
        original.setter(kind, value)
        chain.append(dict(index=index, kind=kind, value=value,
                          selection=selection, records=original.records()))
        original.previews.clear()
        original.fallback.clear()
    (HERE / "cases.json").write_text(json.dumps(rows, indent=2) + "\n")
    (HERE / "original-vectors.bin").write_bytes(wire)
    (HERE / "selection.json").write_text(json.dumps(scrolls, indent=2) + "\n")
    (HERE / "selection-edit-chain.json").write_text(json.dumps(chain, indent=2) + "\n")
    result = dict(result="PASS-original-per-image-global-scalar-routing-and-HScroll",
                  scalar_cases=len(rows), selection_cases=len(scrolls), sequential_edits=len(chain),
                  data=pin(wire), setters={str(k): hex(v) for k, v in SETTERS.items()},
                  getters={str(k): hex(v) for k, v in GETTERS.items()},
                  DS=pin((ROOT / "extracted/catalog/English/ScanDriver/M1130.ds").read_bytes()),
                  actual_vector_lookup_record_get_clear_add_and_HScroll=True,
                  preallocated_record_storage_and_logging_CRT_UI_MFC_boundaries_are_fixtures=True,
                  original_allocator_constructor_UI_rendering=False, Windows_execution=False,
                  USB_opened=False, driver_complete=False, seconds=time.monotonic()-start)
    (HERE / "reference.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
