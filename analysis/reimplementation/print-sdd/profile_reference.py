"""Compare the new SDD defaults provider with original GC profile readers."""
import argparse
import configparser
import hashlib
import importlib.util
import json
import re
from pathlib import Path
import struct

from unicorn import x86_const as X

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "extracted/catalog/English/PrntDriver/HPM1130SD.SDD"
MODEL = "HP LaserJet Professional M1136 MFP"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


geometry = load("sdd_geometry", HERE / "reference.py")
defaults = load("sdd_defaults", HERE.parent / "print-defaults/reference.py")


class ProfileReference(geometry.Reference):
    def observe_list(self, address, *prefix, stride=1, limit=63):
        out = 0x201b0100
        self.mu.mem_write(out, bytes(512))
        result = self.call(address, self.printer, *prefix, out, *([32] if address == 0x01065fa0 else []))
        assert result <= limit
        return struct.unpack(f"<{result * stride}i", self.mu.mem_read(out, result * stride * 4))

    def hook(self, machine, address, size, data):
        if address == 0x11062d30:
            stack = machine.reg_read(X.UC_X86_REG_ESP)
            source, key, out = (self.get(stack + i * 4) for i in (3, 4, 5))
            section = self.text(source).lower()
            value = self.config_source.get(section, {}).get(self.text(key).lower())
            if value:
                self.put(out, int(value.split()[0], 0))
            self.ret(int(value is not None), 5)
            return
        super().hook(machine, address, size, data)

    def observe_profiles(self):
        out = 0x201b0100
        self.mu.mem_write(0x20176000, b"Fields\0")
        fields_count = self.call(0x010637b0, self.printer, 2, 0x20176000, 3, out, 128)
        fields = struct.unpack(f"<{fields_count}i", self.mu.mem_read(out, fields_count * 4))
        return dict(
            bins=self.observe_list(0x01065dd0, limit=17),
            papers=self.observe_list(0x01065c60, 7, limit=128),
            media=self.observe_list(0x01065e00, limit=12),
            resolutions=self.observe_list(0x01065e30, stride=2, limit=21),
            nup=self.observe_list(0x01065fa0, limit=32),
            fields=fields,
        )


class DefaultsReference(defaults.Reference):
    def __init__(self, config, country, measure):
        self.sdd = config
        profile = defaults.old.profile(0)
        paper = config["defaultpaper"].get(str(country))
        profile.update(country=country, measure=measure, measure_available=1,
                       country_available=1, has_paper=int(paper is not None),
                       paper=int(paper) if paper else 1)
        env = [1, 10, 2, 1, 1, 0x600, country, measure, 1, 1, 0, 15, 45]
        super().__init__(profile, env, [], [None])

    def read(self, section, key, default, file, string=False):
        assert file == "fixture.ini"
        section = "DefaultPrinter" if section == "DefaultPrinter" else MODEL
        value = self.sdd[section.lower()].get(key.lower())
        if string:
            return value
        if not value:
            return default
        digits = re.match(r"[+-]?(?:0x[0-9a-fA-F]+|[0-9]+)", value)
        return int(digits[0], 0) & 0xffffffff if digits else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir()
    raw = SOURCE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "bd9dd373d1fcf887a9c0aed5005c5c17b03da94a2476ece114101c6298a0f913"
    source = configparser.ConfigParser(interpolation=None, strict=False, inline_comment_prefixes=(";",))
    source.read_string(raw.decode("ascii"))
    config = {section.lower(): source[section] for section in source.sections()}
    lists = ProfileReference(config, MODEL, 86, 0).observe_profiles()
    records = []
    output = bytearray()
    for values in lists.values():
        output.extend(struct.pack(f"<I{len(values)}i", len(values), *values))
    for country, measure in ((1, 1), (2, 0), (86, 0)):
        ref = DefaultsReference(config, country, measure)
        status, ansi, size, version = ref.observe(bytes(2048))
        assert status == 1 and size == 156
        prefix = ansi[:size + 0x334]
        output.extend(struct.pack("<2i", country, measure) + prefix)
        records.append(dict(country=country, measure=measure, size=size, version=version,
                            sha256=hashlib.sha256(prefix).hexdigest()))
    (args.output / "profile.bin").write_bytes(output)
    result = dict(lists=lists, defaults=records, sha256=hashlib.sha256(output).hexdigest())
    (args.output / "profile.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
