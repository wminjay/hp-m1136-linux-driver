"""Observe original GC paper geometry with values from the actual SDD file."""
import argparse
import configparser
import hashlib
import importlib.util
import json
from pathlib import Path
import struct

from unicorn import x86_const as X

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SDD = ROOT / "extracted/catalog/English/PrntDriver/HPM1130SD.SDD"
spec = importlib.util.spec_from_file_location(
    "prior", HERE.parent / "print-context/reference.py"
)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)


class Reference(prior.mode.Reference):
    def __init__(self, source, model, country, measure):
        super().__init__(prior.old.profile(0), {})
        self.config_source = source
        self.measure = measure
        self.country = country
        self.work = 0x201a0000
        self.mu.mem_map(0, 0x1000)
        self.put(self.work + 0x6c, self.get(0x110b0050))
        self.put(self.work + 0x68, self.get(0x110afe70))
        self.printer = 0x200b0000
        self.mu.mem_write(0x20170000, model.encode("ascii") + b"\0")
        self.mu.mem_write(0x20180000, b"HPM1130SD.SDD\0")
        self.mu.mem_write(
            self.printer,
            struct.pack("<9I", 0, 0, 0x1136, 0x11000000, 0, 0, 0x20170000, 0, 0),
        )

    def hook(self, m, address, size, data):
        sp = m.reg_read(X.UC_X86_REG_ESP)
        name = self.imports.get(address)
        arg = lambda i: self.get(sp + 4 + 4 * i)
        if address == 0x11033ca0:
            self.creturn(0x20100000, 0)
            return
        if address == 0x11062850:
            key = arg(1)
            if key not in self.strings:
                pointer = 0x200f0000 + len(self.strings) * 128
                self.strings[key] = pointer
                m.mem_write(pointer, prior.STRINGS[key].encode("ascii") + b"\0")
            self.creturn(self.strings[key], 2)
            return
        if address == 0x11062770:
            raw = prior.STRINGS[arg(1)].encode("ascii")[:arg(3) - 1]
            m.mem_write(arg(2), raw + b"\0")
            self.ret(len(raw), 4)
            return
        if address == 0x110627e0:
            self.creturn(0x20190000, 1)
            return
        if address == 0x110628d0:
            self.creturn(0x20180000, 3)
            return
        if address == 0x11062d30:
            assert arg(1) == 2 and self.text(arg(2)) == "Units"
            key = self.text(arg(3)).lower()
            value = self.config_source["units"].get(key)
            if value:
                self.put(arg(4), int(value.split()[0], 0))
            self.ret(int(value is not None), 5)
            return
        if address == 0x11066660:
            self.ret(2, 7)  # A test queue with no registry overrides.
            return
        if name in ("GetPrivateProfileIntA", "GetPrivateProfileStringA"):
            section, key = self.text(arg(0)), self.text(arg(1))
            value = self.config_source.get(section.lower(), {}).get(key.lower())
            if name.endswith("IntA"):
                self.ret(int(value.split()[0], 0) if value else arg(2), 4)
            else:
                raw = (value or self.text(arg(2))).encode("ascii")[:arg(4) - 1]
                m.mem_write(arg(3), raw + b"\0")
                self.ret(len(raw), 6)
            return
        if name == "GetProfileIntA":
            assert self.text(arg(0)).lower() == "intl"
            key = self.text(arg(1)).lower()
            self.ret({"icountry": self.country, "imeasure": self.measure}[key], 3)
            return
        if name == "TlsGetValue":
            self.ret(0x3000f200, 1)
            return
        if address == 0x3000f200:
            self.ret(self.work, 1)
            return
        if name == "GetLastError":
            self.ret(0, 0)
            return
        if name == "SetLastError":
            self.ret(0, 1)
            return
        if name == "lstrcatA":
            raw = self.text(arg(0)) + self.text(arg(1))
            m.mem_write(arg(0), raw.encode("ascii") + b"\0")
            self.ret(arg(0), 2)
            return
        if name == "MulDiv":
            self.ret(prior.old.muldiv(arg(0), arg(1), arg(2)), 3)
            return
        if name in ("lstrlenA", "lstrcpyA", "lstrcpynA"):
            if name == "lstrlenA":
                self.ret(len(self.text(arg(0))), 1)
            else:
                raw = self.text(arg(1)).encode("ascii")
                if name == "lstrcpynA":
                    raw = raw[:arg(2) - 1]
                m.mem_write(arg(0), raw + b"\0")
                self.ret(arg(0), 2 if name == "lstrcpyA" else 3)
            return
        if name == "wsprintfA":
            fmt = self.text(arg(1))
            assert fmt == "%d", fmt
            raw = str(prior.old.signed(arg(2))).encode("ascii")
            m.mem_write(arg(0), raw + b"\0")
            self.creturn(len(raw), 3)
            return
        prior.old.Reference.hook(self, m, address, size, data)

    def observe(self, paper, orientation):
        rect, size = 0x201b0000, 0x201b0040
        result = self.call(
            0x01064a80, self.printer, paper & 0xffffffff, orientation, rect, size
        )
        return result, struct.unpack("<6i", self.mu.mem_read(rect, 24)), struct.unpack(
            "<4i", self.mu.mem_read(size, 16)
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = SDD.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "bd9dd373d1fcf887a9c0aed5005c5c17b03da94a2476ece114101c6298a0f913"
    config = configparser.ConfigParser(interpolation=None, strict=False, inline_comment_prefixes=(";",))
    config.read_string(raw.decode("ascii"))
    config = {section.lower(): config[section] for section in config.sections()}
    codes = [int(code) for code in config["defaultprinter"]["papers"].split(",")]
    codes += sorted(set(range(43)) - set(codes)) + [256, -1]
    records = []
    wire = bytearray()
    models = ("HP LaserJet Professional M1136 MFP", "HP LaserJet Professional M1139 MFP")
    for model_index, model in enumerate(models):
        for country, measure in [(1, 1), (2, 0), (86, 0)]:
            ref = Reference(config, model, country, measure)
            for paper in codes:
                for orientation in (0, 1):
                    status, area, size = ref.observe(paper, orientation)
                    wire.extend(struct.pack(
                        "<16i", model_index, country, measure, paper, orientation, status,
                        *area, *size,
                    ))
                    records.append(dict(
                        model=model, country=country, measure=measure,
                        paper=paper, orientation=orientation, status=status, area=area, size=size,
                    ))
    args.output.mkdir()
    (args.output / "reference.json").write_text(json.dumps(records, indent=2) + "\n")
    (args.output / "geometry.bin").write_bytes(wire)
    print(f"{len(records)} original GC results")


if __name__ == "__main__":
    main()
