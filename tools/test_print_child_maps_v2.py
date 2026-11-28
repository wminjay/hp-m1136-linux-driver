# SPDX-License-Identifier: GPL-2.0-or-later
"""Full synthetic backend maps. No procfs, SSH, controller or native process."""
from dataclasses import replace
import hashlib
import os
import stat
import unittest

from driver_reimplementation import print_child_maps as old
from driver_reimplementation import print_child_maps_v2 as new
from driver_reimplementation.print_transaction import TransactionFault

F = new.FileFact
U = '/usr/lib/arm-linux-gnueabihf/'
I = '/home/jamie/m1136-driver-builds/gate-b2-20261118-151327/registry/parent-artifacts/backend'
L = U+'libarmmem-v6l.so'
C = U+'libc.so.6'
D = U+'ld-linux-armhf.so.3'
P = '/etc/ld.so.preload'
# Inodes are deliberately synthetic. st_mode includes file type bits.
FILES = (F(I,43824,'c2dfa805419667a91051b134fae83acc7a489fef7cbdc11679cf95314dc7fb68',1000,0o100500,179,2,10),
         F(C,1508068,'431c4b437fefaee3f5bd149cd57cabd5742fbeffc45a1ae018c40301b7feaff9',0,0o100755,179,2,20),
         F(D,167456,'ff87e5bd53fecc164dc499c5bccdef960b9c057f30ad0a601378c8bbdb9afca7',0,0o100755,179,2,30),
         F(L,9512,'aab4f3f21955a90103056c5c9fe09685fe4d81320fa8a5b62d279c5135d7cc8d',0,0o100644,179,2,40),
         F(P,54,'c9e8d08ca797596f66cf389983cc0a630f2a9332c41922635eaadad24154268a',0,0o100644,179,2,50))

def row(lo,hi,p,o=0,ino=0,name='',dev=None):
    return f'{lo:08x}-{hi:08x} {p} {o:08x} {dev or ("b3:02" if ino else "00:00")} {ino}   {name}\n'.encode()
A=row(0x10000,0x15000,'r-xp',0,10,I);H=row(0x20000,0x24000,'rw-p',name='[heap]')
B=row(0x100000,0x110000,'r-xp',0,20,C);BR=row(0x110000,0x111000,'rw-p',0x10000,20,C)
E=row(0x200000,0x202000,'r-xp',0,40,L);G=row(0x202000,0x211000,'---p',0x2000,40,L)
R=row(0x211000,0x212000,'r--p',0x1000,40,L);W=row(0x212000,0x213000,'rw-p',0x2000,40,L)
T=row(0x300000,0x304000,'r-xp',0,30,D);AN=row(0x400000,0x401000,'rw-p')
S=row(0x70000000,0x70004000,'rw-p',name='[stack]');SG=row(0x70008000,0x70009000,'r-xp',name='[sigpage]')
V=row(0xffff0000,0xffff1000,'r-xp',name='[vectors]')
RAW=A+H+B+BR+E+G+R+W+T+AN+S+SG+V

def mutate(i,**kw):return FILES[:i]+(replace(FILES[i],**kw),)+FILES[i+1:]

class FixedMapsTests(unittest.TestCase):
    def refused(self,raw=RAW,files=FILES):
        with self.assertRaises(TransactionFault):new.assess_fixed_maps(raw,files)

    def test_all_rows_and_pins_together(self):
        v=new.assess_fixed_maps(RAW,FILES)
        self.assertEqual(v['maps_sha256'],hashlib.sha256(RAW).hexdigest());self.assertEqual(v['mapping_count'],13)
        self.assertEqual(v['file_mapping_counts'],(1,2,1,4));self.assertEqual(v['sigpage_count'],1)
        self.assertFalse(v['production_authorized']);self.assertFalse(v['mapped_memory_verified']);self.assertEqual(v['authorization'],'not-established')

    def test_old_parser_still_refuses_each_addition(self):
        expected=tuple(old.MappedFile(f.path,os.makedev(f.major,f.minor),f.inode,f.size) for f in FILES[:3]);ordinary=A+H+B+BR+T+AN+S+V
        self.assertEqual(old.assess_maps(ordinary,expected)['file_mapping_counts'],[1,2,1])
        for raw in (RAW,ordinary.replace(V,SG+V)):
            with self.assertRaises(TransactionFault):old.assess_maps(raw,expected)
        self.refused(ordinary)

    def test_fixed_file_bindings(self):
        for i in range(5):
            for kw in (dict(size=FILES[i].size+1),dict(sha256='f'*64),dict(uid=True),dict(path=FILES[i].path+'.old'),dict(mode=stat.S_IFLNK|0o644)):
                with self.subTest(i=i,kw=kw):self.refused(files=mutate(i,**kw))
        self.refused(files=mutate(0,sha256='7edabd4e3fa3f63afa34981c3dd70a6e8a4cc7aad9bd7762f01d2965e57410ee'))
        self.refused(files=mutate(4,mode=0o100664));self.refused(files=mutate(3,uid=1000))

    def test_identity_types_order_and_aliases(self):
        for files in (FILES[:-1],FILES[::-1],list(FILES),mutate(4,inode=10),mutate(1,minor=True),mutate(3,inode=0),mutate(2,major=256),mutate(1,major=0,minor=0)):
            self.refused(files=files)

    def test_missing_roles_and_required_pages(self):
        for part in (A,B,E,G,R,W,T,S,SG,V):
            with self.subTest(part=part[:30]):self.refused(RAW.replace(part,b''))

    def test_gap_is_not_a_general_exemption(self):
        for a,b in [(b'---p',x) for x in (b'r--p',b'rw-p',b'r-xp',b'rwxp',b'---s')]+[(b'00002000',b'00001000'),(b'00211000',b'00210000'),(b'40 ',b'20 ')]:
            self.refused(RAW.replace(G,G.replace(a,b)))
        self.refused(RAW.replace(T,row(0x300000,0x340000,'---p',0,30,D)+row(0x340000,0x341000,'r-xp',0,30,D)))

    def test_dso_layout_strict(self):
        for piece,a,b in ((E,b'00202000',b'00201000'),(R,b'r--p',b'rw-p'),(W,b'00002000',b'00000000'),(W,b'rw-p',b'rw-s'),(G,b'b3:02',b'b3:01')):
            self.refused(RAW.replace(piece,piece.replace(a,b)))
        self.refused(RAW.replace(W,W+row(0x213000,0x214000,'r--p',0,40,L)))

    def test_aslr_does_not_pin_absolute_dso_or_sigpage_address(self):
        shifted=(row(0x220000,0x222000,'r-xp',0,40,L)+row(0x222000,0x231000,'---p',0x2000,40,L)+
                 row(0x231000,0x232000,'r--p',0x1000,40,L)+row(0x232000,0x233000,'rw-p',0x2000,40,L))
        raw=RAW.replace(E+G+R+W,shifted).replace(SG,row(0x72000000,0x72001000,'r-xp',name='[sigpage]'))
        self.assertEqual(new.assess_fixed_maps(raw,FILES)['mapping_count'],13)

    def test_sigpage_strict(self):
        for a,b in ((b'70009000',b'7000a000'),(b'r-xp',b'rw-p'),(b'r-xp',b'r-xs'),(b'00000000 00:00',b'00001000 00:00'),(b'00:00 0',b'b3:02 40'),(b'[sigpage]',b'[sigpage] '),(b'[sigpage]',b'')):
            self.refused(RAW.replace(SG,SG.replace(a,b)))
        self.refused(RAW.replace(V,row(0x7000a000,0x7000b000,'r-xp',name='[sigpage]')+V))

    def test_vectors_and_stack_strict(self):
        for a,b in [(V,V.replace(b'r-xp',b'--xp')),(V,V.replace(b'ffff0000-ffff1000',b'fffe0000-fffe1000')),(S,S.replace(b'rw-p',b'rwxp'))]:self.refused(RAW.replace(a,b))
        for n in ('[vdso]','[vvar]','[other]','[stack]'):
            self.refused(RAW.replace(S,S+row(0x70004000,0x70005000,'rw-p',name=n)))

    def test_global_order_crosses_legacy_boundary(self):
        for raw in (RAW.replace(E+G,G+E),RAW.replace(E,E+row(0x201000,0x202000,'rw-p')),RAW.replace(SG,SG.replace(b'70008000',b'70003000')),RAW.replace(T,T.replace(b'00300000',b'00212000'))):self.refused(raw)

    def test_config_alias_unknown_and_anonymous_exec(self):
        for m in (row(0x500000,0x501000,'r--p',0,50,P),row(0x500000,0x501000,'r-xp',0,40,'/alias'),row(0x500000,0x501000,'r-xp'),row(0x500000,0x501000,'rw-s')):self.refused(RAW.replace(S,m+S))
        self.refused(RAW.replace(L.encode(),(L+' (deleted)').encode()))

    def test_legacy_roles_still_checked(self):
        for part,a,b in [(A,b'r-xp',b'rwxp'),(A,b'00000000 b3',b'00001000 b3'),(A,b'10   ',b'11   '),(B,b'r-xp',b'r--p'),(BR,b'00010000',b'ff000000'),(T,b'r-xp',b'r-xs')]:self.refused(RAW.replace(part,part.replace(a,b)))

    def test_raw_bounds_and_grammar(self):
        for raw in (bytearray(RAW),RAW[:-1],RAW+b'\n',RAW.replace(G,G.replace(b'---p',b' --p')),RAW.replace(SG,SG.replace(b'70008000',b'70008001')),RAW*257,RAW.replace(E,E.replace(b'   /',b' '*1600+b'/'))):self.refused(raw)

    def test_pair_changes_even_if_both_independently_match(self):
        def pair(raw,files):return new.assess_fixed_pair(RAW,FILES,raw,files)
        self.assertEqual(pair(RAW,FILES)['samples'],2);self.assertFalse(pair(RAW,FILES)['continuous_identity_proven'])
        for raw,files in ((RAW.replace(AN,b''),FILES),(RAW,mutate(4,inode=51)),(RAW.replace(b'b3:02 40',b'b3:02 41'),mutate(3,inode=41))):
            new.assess_fixed_maps(raw,files)
            with self.assertRaises(TransactionFault):pair(raw,files)

if __name__=='__main__':unittest.main()
