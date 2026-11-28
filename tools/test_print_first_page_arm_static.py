import unittest
from tools.print_first_page_arm_static import CORE,GATE,USB,needed_edges,object_facts

class StaticScope(unittest.TestCase):
    header='  Type: REL (Relocatable file)\n  Machine: ARM\nELF32 little endian Version5 EABI'
    attrs='  Tag_CPU_arch: v6\n  Tag_ABI_VFP_args: VFP registers\n'
    def symbols(self):return '\n'.join(['00000000 T '+n for n in sorted(CORE)]+['         U '+n for n in sorted(USB|{GATE})])
    def test_expected_unlinked_profile(self):
        self.assertEqual(object_facts(self.header,self.attrs,self.symbols())['missing_gate'],GATE)
    def test_neither_live_gate_nor_fake_export_nor_executable(self):
        for s in ('00000000 T '+GATE,'00000000 T libusb_open','00000000 T main','00000000 T pu_test_clock'):
            with self.subTest(s=s),self.assertRaises(ValueError):object_facts(self.header,self.attrs,self.symbols()+'\n'+s)
        with self.assertRaises(ValueError):object_facts(self.header.replace('REL','EXEC'),self.attrs,self.symbols())
        with self.assertRaises(ValueError):object_facts(self.header,self.attrs,self.symbols().replace('U '+GATE,'w '+GATE))
    def test_missing_usb_import(self):
        with self.assertRaises(ValueError):object_facts(self.header,self.attrs,self.symbols().replace('U libusb_close','U wrong'))
    def dynamic(self,rows):return '\nDynamic section at offset 0x100 contains entries:\n'+rows+'\n 0x00000000 (NULL) 0x0\n'
    def test_static_declared_edges_only(self):
        row='  0x00000001 (NEEDED) Shared library: [libc.so.6]'
        self.assertEqual(needed_edges(self.dynamic(row)),['libc.so.6']); self.assertEqual(needed_edges(self.dynamic('')),[])
        for bad in (row+'\n'+row,row.replace('libc.so.6','other.so'),row.replace('libc.so.6','/lib/libc.so.6'),row+'\n 0x0000000f (RPATH) [foo]',row[:-1]):
            with self.subTest(bad=bad),self.assertRaises(ValueError):needed_edges(self.dynamic(bad))

if __name__=='__main__':unittest.main()
