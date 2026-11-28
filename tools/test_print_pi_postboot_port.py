"""Post-boot identity controls; no device files or Pi connections."""
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from tools import print_pi_postboot_port as p

# Previously observed sysfs descriptor DATA, not a device read by this test.
RAW=bytes.fromhex('1201000200000040f0032a0400010102030109025500030100c03109040000020701020407050102000200070581020002000904010003ff02100607050202000200070582020002000705830308000c0904020002ffffff070705050200020007058502000200')
UUID=b'11111111-2222-4333-8444-555555555555\n'


class FixedPort(unittest.TestCase):
    def setUp(self):
        self.leaves=dict(p.MATCH, boot_id=UUID, descriptors=RAW, devnum=b'4\n', dev=b'189:3\n')
        self.char=SimpleNamespace(st_mode=stat.S_IFCHR,st_rdev=p.os.makedev(189,3),st_dev=1,st_ino=1,st_ctime_ns=1)
        self.patches=[patch.object(p,'read',side_effect=lambda path,n:self.leaves[path.name]),
                      patch.object(Path,'stat',return_value=SimpleNamespace(st_mode=stat.S_IFDIR,st_dev=3,st_ino=3)),
                      patch.object(p.os,'lstat',return_value=self.char)]
        _,_,self.node=[self.enterContext(x) for x in self.patches]

    def test_new_locator_not_old_path(self):
        r=p.inspect(); self.assertFalse(r['old_address_matches']);self.assertFalse(r['submit_permitted'])
        self.assertEqual([c.args for c in self.node.call_args_list],[('/dev/bus/usb/001/004',)]*2)
        self.assertEqual((r['candidate']['major'],r['candidate']['minor']),(189,3))

    def test_same_address_is_not_approval(self):
        self.leaves.update(devnum=b'7',dev=b'189:6');self.char.st_rdev=p.os.makedev(189,6)
        r=p.inspect();self.assertTrue(r['old_address_matches']);self.assertFalse(r['submit_permitted'])

    def test_mismatch_never_falls_back(self):
        for key,val in [('serial',b'unknown'),('devpath',b'1.2'),('descriptors',RAW[:-1]),('dev',b'189:6'),
                        ('devnum',b'128'),('devnum',b'../7'),('boot_id',b'bad')]:
            with self.subTest(key=key),patch.dict(self.leaves,{key:val}):
                self.assertIsNone(p.inspect()['candidate']);self.node.assert_not_called()

    def test_absent_node_and_wrong_kind_or_rdev(self):
        self.node.side_effect=FileNotFoundError(2,'sensitive path');r=p.inspect()
        self.assertEqual(r['reason'],'before:os-error-2');self.assertNotIn('sensitive',str(r))
        self.node.side_effect=None
        for mode,minor in ((stat.S_IFCHR,6),(stat.S_IFLNK,3),(stat.S_IFREG,3)):
            self.char.st_mode=mode;self.char.st_rdev=p.os.makedev(189,minor)
            self.assertIsNone(p.inspect()['candidate'])

    def test_changed_second_observation(self):
        sample=p.observation()
        for key in ('boot_tag','port_inode','address','node_inode','node_ctime_ns'):
            with patch.object(p,'observation',side_effect=[sample,dict(sample,**{key:None})]):
                r=p.inspect();self.assertIsNone(r['candidate']);self.assertEqual(r['reason'],'after:observations-differ')

if __name__=='__main__':unittest.main()
