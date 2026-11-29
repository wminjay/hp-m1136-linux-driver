"""Observe original GC DeviceCapabilities scalar values and list payloads."""
import argparse
import configparser
import hashlib
import importlib.util
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ORIGINAL = ROOT / "extracted/drv32/HPM1210GC.dll"
SHA256 = "346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6"
ENTRY = 0x0109b490


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assert hashlib.sha256(ORIGINAL.read_bytes()).hexdigest() == SHA256
    spec = importlib.util.spec_from_file_location(
        "sdd_profile", HERE.parent / "print-sdd/profile_reference.py"
    )
    profile = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(profile)
    config = configparser.ConfigParser(interpolation=None, strict=False, inline_comment_prefixes=(";",))
    config.read(profile.SOURCE, encoding="ascii")
    original = {name.lower(): config[name] for name in config.sections()}
    reference = profile.ProfileReference(original, profile.MODEL, 86, 0)
    mode_address, output_address = 0x20080000, 0x201b0100
    mode = bytearray(156 + 0x334)
    # Use the original ANSI layout and enable the public list selector bits.
    fields = 0x3F0F
    struct.pack_into("<HHHHI", mode, 32, 0x401, 0x600, 156, 0x334, fields)
    reference.mu.mem_write(mode_address, bytes(mode))

    scalars = {1: fields, 7: 1, 8: 220, 9: 0x334,
               10: 0x401, 11: 0x600, 18: 999, 22: 0, 32: 0}
    for selector, wanted in scalars.items():
        assert reference.call(ENTRY, reference.printer, selector, 0, mode_address) == wanted

    struct.pack_into("<I", mode, 40, fields | 0x8000)
    reference.mu.mem_write(mode_address, bytes(mode))
    assert reference.call(ENTRY, reference.printer, 22, 0, mode_address) == 1
    struct.pack_into("<I", mode, 40, fields)
    reference.mu.mem_write(mode_address, bytes(mode))

    wire = bytearray()
    records = ((2, 18, 2), (3, 18, 8), (6, 5, 2), (12, 5, 24), (13, 1, 8), (16, 18, 64))
    for selector, count, size in records:
        reference.mu.mem_write(output_address, bytes(2048))
        assert reference.call(ENTRY, reference.printer, selector, 0, mode_address) == count
        assert reference.call(ENTRY, reference.printer, selector, output_address, mode_address) == count
        payload = bytes(reference.mu.mem_read(output_address, count * size))
        if selector in (12, 16):
            # Original SU converts these ANSI slots to wide strings.
            payload = b"".join(
                payload[offset:offset + size].split(b"\0", 1)[0].decode("ascii")
                .encode("utf-16le").ljust(2 * size, b"\0")
                for offset in range(0, len(payload), size)
            )
        wire.extend(struct.pack("<III", selector, count, len(payload)))
        wire.extend(payload)
    with args.output.open("xb") as output:
        output.write(wire)
    print(f"{len(scalars) + 1} original scalar cases and {len(records)} original list selectors passed")
    print(hashlib.sha256(wire).hexdigest())


if __name__ == "__main__":
    main()
