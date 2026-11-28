"""Synthetic DATA regressions. No SSH, procfs or native processes."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import print_arm_layout_control as c

INV = {k:dict(path=p, id=[179,2,i+1]) for i,(k,p) in enumerate((('control','/usr/bin/sleep'),('libc','/lib/c'),('loader','/lib/l'),('armmem_v6',c.LIBPATH)))}
INV['armmem_v6'].update(sha256=c.LIBPIN,bytes=9512)
LIB = c.LIBPATH.encode()
ROWS = (b'100000-102000 r-xp 00000000 b3:02 4 '+LIB+b'\n'
        b'102000-111000 ---p 00002000 b3:02 4 '+LIB+b'\n'
        b'111000-112000 r--p 00001000 b3:02 4 '+LIB+b'\n'
        b'112000-113000 rw-p 00002000 b3:02 4 '+LIB+b'\n'
        b'900000-901000 r-xp 00000000 00:00 0 [sigpage]\n'
        b'ffff0000-ffff1000 r-xp 00000000 00:00 0 [vectors]\n')

class Cases(unittest.TestCase):
    def test_shape(self):
        v=c.summarize(ROWS,INV);self.assertTrue(all(v[k] for k in ('library_shape_matches','sigpage_shape_matches','vectors_shape_matches')));self.assertEqual(v['other_unexpected_rows'],0)
    def test_library_mutants(self):
        for a,b in [(b'---p',x) for x in (b'r--p',b'rwxp',b'---s')]+[(b'102000-111000',b'103000-111000'),(b'00002000',b'00001000'),(b'00001000',b'00002000'),(b'112000-113000',b'112000-114000'),(b'111000-112000 r--p',b'111000-112000 rw-p')]:
            with self.subTest(a=a,b=b):self.assertFalse(c.summarize(ROWS.replace(a,b,1),INV)['library_shape_matches'])
    def test_gap_absent(self):self.assertFalse(c.summarize(ROWS.replace(ROWS.splitlines(True)[1],b''),INV)['library_shape_matches'])
    def test_sigpage_mutants(self):
        for a,b in [(b'900000-901000',b'900000-902000'),(b'00:00 0 [sigpage]',b'00:01 1 [sigpage]'),(b'00000000 00:00 0 [sigpage]',b'00001000 00:00 0 [sigpage]'),(b'r-xp 00000000 00:00 0 [sigpage]',b'rwxp 00000000 00:00 0 [sigpage]'),(b'[sigpage]',b'[other]')]:
            with self.subTest(a=a):self.assertFalse(c.summarize(ROWS.replace(a,b),INV)['sigpage_shape_matches'])
    def test_duplicate_sigpage(self):
        v=c.summarize(ROWS.replace(b'ffff0000-',b'910000-911000 r-xp 00000000 00:00 0 [sigpage]\nffff0000-'),INV);self.assertEqual(v['sigpage_count'],2);self.assertFalse(v['sigpage_shape_matches'])
    def test_vectors_fixed_location(self):self.assertFalse(c.summarize(ROWS.replace(b'ffff0000-ffff1000',b'fffe0000-fffe1000'),INV)['vectors_shape_matches'])
    def test_alias(self):
        v=c.summarize(ROWS.replace(LIB,b'/undisclosed',1),INV);self.assertEqual(v['alias_rows'],1);self.assertFalse(v['library_shape_matches']);self.assertNotIn('undisclosed',str(v))
    def test_path_substitution(self):self.assertEqual(c.summarize(ROWS.replace(b'b3:02 4',b'b3:02 1',1),INV)['path_id_mismatches'],1)
    def test_extra_anonymous_exec(self):self.assertEqual(c.summarize(ROWS.replace(b'[sigpage]',b''),INV)['other_unexpected_rows'],1)
    def test_extra_file(self):self.assertEqual(c.summarize(ROWS+b'ffff1000-ffff2000 r--p 00000000 08:01 55 /another\n',INV)['other_unexpected_rows'],1)
    def test_order_bounds(self):
        for val in (ROWS[:-1],ROWS*260,ROWS.replace(b'102000-111000',b'101000-111000'),ROWS.replace(b'111000-112000',b'111001-112000')):
            with self.assertRaises(ValueError):c.summarize(val,INV)
    def test_fixed_library(self):
        with self.assertRaises(ValueError):c.summarize(ROWS,dict(INV,armmem_v6=dict(INV['armmem_v6'],sha256='0'*64)))

if __name__=='__main__':unittest.main()
