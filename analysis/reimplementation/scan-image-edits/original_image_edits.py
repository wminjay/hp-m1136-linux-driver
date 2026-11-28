"""Execute original per-image/global scalar edit wrappers and UI selection.

Actual vector lookup, scalar routing, record get/erase/append and OnHScroll
instructions run. Arrays have reserved capacity. Logging, CRT storage, cursor/
UI work and MFC fallback are fixtures. No SDK constructor, allocator or OS.
"""
from pathlib import Path
import importlib.util
import struct
from unicorn import x86_const as X

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "image_edits_original_base", HERE.parent / "scan-image-list/original_images.py"
)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

SETTERS = {2: 0x100086F0, 3: 0x100088D0, 4: 0x10008750,
           7: 0x100087B0, 8: 0x10008810, 9: 0x10008870, 10: 0x10008A20}
GETTERS = {0: 0x10007E90, 2: 0x10007D90, 5: 0x10007ED0,
           6: 0x10007D40, 7: 0x10007DD0, 8: 0x10007E10, 9: 0x10007E50}


class Original(base.Images):
    banks = (0x1007E00C, 0x20050790, 0x20051790)
    storage = (0x20080000, 0x20081000, 0x20082000)

    def hook(self, m, address, size, context):
        sp = m.reg_read(X.UC_X86_REG_ESP)
        if self.mode == "image-edits":
            args = lambda n: struct.unpack("<" + "I" * n, m.mem_read(sp + 4, n * 4))
            if address == 0x1001BD10:
                self.returned()
                return
            if address == 0x100265A0:
                target, code = args(2)
                assert code == 8
                # Recorded log-label CString boundary, with a shared reference
                # so its actual decrement does not invoke an allocator.
                m.mem_write(0x2008300C, struct.pack("<I", 2))
                m.mem_write(target, struct.pack("<I", 0x20083010))
                self.returned(target)
                return
            if address in self.imports and self.imports[address][1] == "GetTickCount":
                self.returned(1136)
                return
            if address == 0x10039DC2:
                dst, capacity, src, count = args(4)
                assert count <= capacity <= 256
                assert any(lo <= dst <= src < lo + 256 for lo in self.storage)
                m.mem_write(dst, bytes(m.mem_read(src, count)))
                self.returned(0)
                return
            if address == 0x1003A6E0:
                dst, value, count = args(3)
                assert value == 0 and count <= 256
                assert any(lo <= dst < lo + 256 and dst + count <= lo + 256 for lo in self.storage)
                m.mem_write(dst, bytes(count))
                self.returned(dst)
                return
            if address == 0x10013E60:
                self.previews.append(args(1)[0])
                self.returned(0, 4)
                return
            if address == 0x1002E8EC:
                self.fallback.append(args(3))
                self.returned(0, 12)
                return
        super().hook(m, address, size, context)

    def initialize_edits(self, records, current, use_selected, last=0):
        super().initialize()
        self.mode = "image-edits"
        self.previews, self.fallback = [], []
        m = self.mu
        m.mem_write(0x20020000, struct.pack("<2I", 0x20050000, 0x20051000))
        m.mem_write(0x1007ECEC, struct.pack("<3I", 0x20020000, 0x20020008, 0x20020100))
        m.mem_write(0x1007E004, struct.pack("<I", 2))
        m.mem_write(0x1007A55C, struct.pack("<i", current))
        m.mem_write(0x1007A4D0, struct.pack("<i", last))
        m.mem_write(0x1007DDE6, bytes([use_selected]))
        for obj, storage, rows in zip(self.banks, self.storage, records):
            assert len(rows) < 32
            m.mem_write(obj, struct.pack("<5I", 0, storage, len(rows), 32, 0))
            m.mem_write(storage - 16, b"\xa5" * (16 + 256 + 16))
            m.mem_write(storage, b"".join(struct.pack("<Ii", *r) for r in rows))

    def records(self):
        result = []
        for obj, storage in zip(self.banks, self.storage):
            _, ptr, count, capacity, _ = struct.unpack("<5I", self.mu.mem_read(obj, 20))
            assert ptr == storage and count <= capacity == 32
            assert self.mu.mem_read(storage - 16, 16) == b"\xa5" * 16
            assert self.mu.mem_read(storage + 256, 16) == b"\xa5" * 16
            result.append(list(struct.iter_unpack("<Ii", self.mu.mem_read(storage, count * 8))))
        return result

    def invoke(self, entry, args=(), this=0, pop=0):
        self.reset()
        m = self.mu
        sp = 0x20008000
        m.mem_write(sp, struct.pack("<" + "I" * (len(args) + 1), 0x30000000,
                                   *(v & 0xFFFFFFFF for v in args)))
        m.reg_write(X.UC_X86_REG_ESP, sp)
        m.reg_write(X.UC_X86_REG_ECX, this)
        saved = (X.UC_X86_REG_EBX, X.UC_X86_REG_EBP, X.UC_X86_REG_ESI, X.UC_X86_REG_EDI)
        for i, reg in enumerate(saved):
            m.reg_write(reg, 0x51515150 + i)
        m.emu_start(entry, 0x30000000, count=200000, timeout=2000000)
        assert m.reg_read(X.UC_X86_REG_EIP) == 0x30000000, list(self.trace)
        assert m.reg_read(X.UC_X86_REG_ESP) == sp + 4 + pop, (hex(entry), list(self.trace))
        assert all(m.reg_read(reg) == 0x51515150 + i for i, reg in enumerate(saved))
        return struct.unpack("<i", struct.pack("<I", m.reg_read(X.UC_X86_REG_EAX)))[0]

    def setter(self, kind, value):
        self.invoke(SETTERS[kind], (value,))

    def getter(self, kind):
        return self.invoke(GETTERS[kind])

    def scroll(self, code, position, same_control=True):
        self.invoke(0x10014190, (code, position, 0x20040224 if same_control else 0x20040300),
                    this=0x20040000, pop=12)
        return dict(current=struct.unpack("<i", self.mu.mem_read(0x1007A55C, 4))[0],
                    last=struct.unpack("<i", self.mu.mem_read(0x1007A4D0, 4))[0],
                    previews=self.previews[:], fallback=self.fallback[:])


if __name__ == "__main__":
    o = Original()
    o.initialize_edits([[(2, 17)], [(4, 9)], [(2, -7)]], 1, 1)
    o.setter(2, 29)
    print(o.records(), o.getter(2), o.scroll(8, 0))
