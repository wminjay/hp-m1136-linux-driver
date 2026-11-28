"""Original raw TWAIN layout, scan endpoint slice and crop call boundary.

No operating system or device runs. Logging, selected-image lookup, SDK image
dimensions and the Trim/EqualRect sinks are explicit fixtures. Coordinate,
CRT conversion and control-flow instructions execute from the pinned DS.
"""
from pathlib import Path
import importlib.util
import struct
from unicorn import x86_const as X

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('roi_original_base', HERE.parent/'twain-output-dimensions/original_dimensions.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)


class Original(base.Original):
    def __init__(self):
        self.selected = False
        self.trim = None
        self.crop_rect = None
        super().__init__()

    def hook(self, m, address, count, context):
        sp = m.reg_read(X.UC_X86_REG_ESP)
        if self.mode in ('layout', 'crop'):
            if address in (0x1001bd10, 0x1001b470):
                self.returned()
                return
            if address == 0x1001cd20:
                assert struct.unpack('<I', m.mem_read(sp+4, 4))[0] == 0xffffffff
                self.returned(0x20040000 if self.selected else 0)
                return
            if address == 0x10023f80:
                assert struct.unpack('<2I', m.mem_read(sp+4, 8)) == (0x20040000, 5)
                self.returned(0, 8)
                return
            if address == 0x30000900:
                assert m.reg_read(X.UC_X86_REG_ECX) == 0x20040000
                target = struct.unpack('<I', m.mem_read(sp+4, 4))[0]
                self.trim = tuple(struct.unpack('<4i', m.mem_read(target, 16)))
                self.returned(self.trim_result, 4)
                return
            if address in self.imports:
                name = self.imports[address][1]
                if 'GetWidth@LBitmapBase' in name or 'GetHeight@LBitmapBase' in name:
                    assert m.reg_read(X.UC_X86_REG_ECX) == 0x20040000
                    self.returned(self.width if 'GetWidth@' in name else self.height)
                    return
                if name == 'EqualRect':
                    a, b = struct.unpack('<2I', m.mem_read(sp+4, 8))
                    self.crop_rect = tuple(struct.unpack('<4i', m.mem_read(a, 16)))
                    self.returned(int(bytes(m.mem_read(a, 16)) == bytes(m.mem_read(b, 16))), 8)
                    return
        super().hook(m, address, count, context)

    def layout(self, rect, unit, dpi, selected=False, state=5):
        self.reset()
        self.mode = 'layout'
        self.selected = selected
        m = self.mu
        sp, request, output = 0x20008000, 0x20010000, 0x20011000
        m.mem_write(0x1007d9cc, struct.pack('<4i', *rect))
        m.mem_write(0x200407a4, struct.pack('<4i', *rect))
        for target, value in ((0x1007d9c4, unit), (0x1007a538, dpi), (0x1007a550, state)):
            m.mem_write(target, struct.pack('<I', value))
        m.mem_write(output-16, b'\xa5'*76)
        m.mem_write(request, struct.pack('<4I', 0, 0, 0, output))
        m.mem_write(sp, struct.pack('<2I', 0x30000000, request))
        m.reg_write(X.UC_X86_REG_ESP, sp)
        m.emu_start(0x1001b500, 0x30000000, count=100000, timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_EIP) == 0x30000000
        assert m.reg_read(X.UC_X86_REG_ESP) == sp+4
        assert bytes(m.mem_read(output-16,16)) == b'\xa5'*16
        assert bytes(m.mem_read(output+28,32)) == b'\xa5'*32
        return m.reg_read(X.UC_X86_REG_EAX)&65535, bytes(m.mem_read(output,28))

    def endpoints(self, rect, maximum_right=850, feeder=False):
        self.reset()
        self.mode = 'endpoints'
        m = self.mu
        sp = 0x20008000
        m.mem_write(sp, b'\xa5'*512)
        m.mem_write(0x1007d9ec, struct.pack('<4i', *rect))
        m.mem_write(0x1007dde6, bytes([int(feeder)]))
        m.mem_write(sp+0x14c, struct.pack('<i', maximum_right))
        m.reg_write(X.UC_X86_REG_ESP, sp)
        m.emu_start(0x1001fed6, 0x1001ff89, count=1000, timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_EIP) == 0x1001ff89
        assert m.reg_read(X.UC_X86_REG_ESP) == sp
        return tuple(struct.unpack('<4i', m.mem_read(sp+0x130,16)))

    def crop(self, rect, width, height, dpi, units=1000., cancelled=False, trim_result=1):
        self.reset()
        self.mode = 'crop'
        self.width, self.height, self.trim_result = width, height, trim_result
        self.trim = self.crop_rect = None
        m = self.mu
        sp = 0x20008000
        m.mem_write(0x20040000, struct.pack('<I',0x20042000))
        m.mem_write(0x20042148,struct.pack('<I',0x30000900))
        m.mem_write(0x20011000,struct.pack('<4i',*rect))
        m.mem_write(0x1007dde2,bytes([int(cancelled)]))
        m.mem_write(0x1007dbcc,bytes(2))
        m.mem_write(sp,struct.pack('<4Id',0x30000000,0x20040000,0x20011000,dpi,units))
        m.reg_write(X.UC_X86_REG_ESP,sp)
        m.emu_start(0x10007f10,0x30000000,count=100000,timeout=1000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000
        assert m.reg_read(X.UC_X86_REG_ESP)==sp+24
        condition=struct.unpack('<H',m.mem_read(0x1007dbcc,2))[0]
        return dict(accepted=m.reg_read(X.UC_X86_REG_EAX)&255,condition=condition,rect=self.crop_rect,trim=self.trim)


if __name__ == '__main__':
    o=Original()
    for rect in ((0,0,8500,11690),(-1,-9,8501,11700),(-10,-11,9000,12000)):
        print(rect, 'layout', o.layout(rect,0,150), 'wire',o.endpoints(rect), 'crop',o.crop(rect,1275,1754,150))
