"""Observe the original GC's orientation selector with a supplied page context."""
import configparser
import importlib.util
from pathlib import Path
import struct


def main():
    path = Path(__file__).resolve().parents[1] / "print-sdd/profile_reference.py"
    spec = importlib.util.spec_from_file_location("sdd_profile", path)
    profiles = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(profiles)
    config = configparser.ConfigParser(
        interpolation=None, strict=False, inline_comment_prefixes=(";",)
    )
    config.read(profiles.SOURCE, encoding="ascii")

    class Reference(profiles.ProfileReference):
        def hook(self, machine, address, size, data):
            if address == 0x110999e0:
                stack = machine.reg_read(profiles.X.UC_X86_REG_ESP)
                assert self.get(stack + 4) == self.printer
                context = self.get(stack + 12)
                self.put(context + 0xb8, self.orientation_flags)
                self.ret(context, 0)
                return
            super().hook(machine, address, size, data)

    source = {name.lower(): config[name] for name in config.sections()}
    reference = Reference(source, profiles.MODEL, 86, 0)
    mode_address = 0x20080000
    for fields, flags, expected in ((0x3f0f, 0, 270), (0x3f0f, 8, 90), (0x3f0e, 0, 0xffffffff)):
        mode = bytearray(156 + 0x334)
        struct.pack_into("<HHHHI", mode, 32, 0x401, 0x600, 156, 0x334, fields)
        reference.mu.mem_write(mode_address, bytes(mode))
        reference.orientation_flags = flags
        observed = reference.call(0x0109b490, reference.printer, 17, 0, mode_address)
        assert observed == expected
        print(f"fields={fields:#06x} context_flags={flags:#04x} result={observed:#010x}")


if __name__ == "__main__":
    main()
