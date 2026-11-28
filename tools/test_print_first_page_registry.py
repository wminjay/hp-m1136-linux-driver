"""Fixed-registry traversal, negative evidence and fd cleanup on a model OS."""
from dataclasses import dataclass, replace
import os
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from driver_reimplementation import print_first_page_registry as reg


@dataclass
class Info:
    st_ino:int
    st_mode:int=stat.S_IFDIR|0o755
    st_dev:int=10
    st_uid:int=0
    st_gid:int=0
    st_nlink:int=2
    st_size:int=0
    st_mtime_ns:int=1
    st_ctime_ns:int=1


class Tree:
    O_RDONLY,O_NOFOLLOW,O_CLOEXEC,O_DIRECTORY,O_NONBLOCK = os.O_RDONLY,os.O_NOFOLLOW,os.O_CLOEXEC,os.O_DIRECTORY,os.O_NONBLOCK
    path=os.path

    def __init__(self):
        self.nodes={(None,'/'):Info(1),(1,'var'):Info(2),(2,'lib'):Info(3),
                    (3,'m1136-first-page'):Info(4),(4,'registry'):Info(5,stat.S_IFDIR|0o700,st_uid=1000,st_gid=1000),
                    (4,'registry.id'):Info(6,stat.S_IFREG|0o444,st_size=24,st_nlink=1)}
        self.live={};self.opened={};self.closed=[];self.raw=reg.STAMP.pack(reg.MAGIC,10,5)
        self.uid=1000;self.host='printpi'
    def uname(self):return SimpleNamespace(sysname='Linux',nodename=self.host,machine='armv6l')
    def getuid(self):return self.uid
    def geteuid(self):return self.uid
    def stat(self,name,*,dir_fd,follow_symlinks):
        if follow_symlinks:raise AssertionError('follow symlinks')
        try:return self.nodes[(self.live[dir_fd].st_ino if dir_fd is not None else None,name)]
        except KeyError:raise FileNotFoundError from None
    def open(self,name,flags,*,dir_fd):
        expected=self.O_RDONLY|self.O_NOFOLLOW|self.O_CLOEXEC|(self.O_NONBLOCK if name=='registry.id' else self.O_DIRECTORY)
        if flags!=expected:raise AssertionError('unexpected open mode')
        info=self.stat(name,dir_fd=dir_fd,follow_symlinks=False);fd=10+len(self.opened)
        self.live[fd]=info;self.opened[fd]=name;return fd
    def fstat(self,fd):return self.live[fd]
    def pread(self,fd,n,offset):
        if self.opened[fd]!='registry.id' or (n,offset)!=(25,0):raise AssertionError('unexpected read')
        return self.raw
    def close(self,fd):del self.live[fd];self.closed.append(fd)


class Registry(unittest.TestCase):
    def setUp(self):
        self.tree=Tree();self.enterContext(patch.object(reg,'os',self.tree))
    def tearDown(self):
        self.assertFalse(self.tree.live);self.assertEqual(self.tree.closed,list(reversed(self.tree.opened)))
    def test_exact_preexisting_root_and_stamp(self):
        with reg.open_first_page_registry() as (fd,recheck):
            self.assertEqual(self.tree.opened[fd],'registry');recheck()
            self.assertEqual(list(self.tree.opened.values()),['/','var','lib','m1136-first-page','registry','registry.id'])
    def test_recheck_after_context_cannot_inspect_recycled_fds(self):
        with reg.open_first_page_registry() as (_,recheck):pass
        with self.assertRaisesRegex(reg.RegistryFault,'borrow has ended'):recheck()
    def test_absent_never_provisioned(self):
        del self.tree.nodes[(3,'m1136-first-page')]
        with self.assertRaises(FileNotFoundError),reg.open_first_page_registry():self.fail('yield')
        self.assertEqual(len(self.tree.opened),3)
    def test_wrong_host_or_root_not_substituted(self):
        self.tree.uid=0
        with self.assertRaises(reg.RegistryFault),reg.open_first_page_registry():self.fail('yield')
        self.assertFalse(self.tree.opened)
    def test_writable_ancestor(self):
        self.tree.nodes[(2,'lib')].st_mode=stat.S_IFDIR|0o775
        with self.assertRaises(reg.RegistryFault),reg.open_first_page_registry():self.fail('yield')
    def test_owner_writable_anchor_or_shared_registry_rejected(self):
        self.tree.nodes[(3,'m1136-first-page')].st_uid=1000
        with self.assertRaises(reg.RegistryFault),reg.open_first_page_registry():self.fail('yield')
    def test_registry_not_private(self):
        self.tree.nodes[(4,'registry')].st_mode=stat.S_IFDIR|0o750
        with self.assertRaises(reg.RegistryFault),reg.open_first_page_registry():self.fail('yield')
    def test_special_stamp_rejected_before_open(self):
        self.tree.nodes[(4,'registry.id')].st_mode=stat.S_IFCHR|0o444
        with self.assertRaises(reg.RegistryFault),reg.open_first_page_registry():self.fail('yield')
        self.assertNotIn('registry.id',self.tree.opened.values())
    def test_wrong_binding(self):
        self.tree.raw=reg.STAMP.pack(reg.MAGIC,10,99)
        with self.assertRaises(reg.RegistryFault),reg.open_first_page_registry():self.fail('yield')
    def test_registry_replaced_after_borrow(self):
        with self.assertRaises(reg.RegistryFault),reg.open_first_page_registry() as (_,check):
            k=(4,'registry');self.tree.nodes[k]=replace(self.tree.nodes[k],st_ino=100);check()
    def test_stamp_changed_after_borrow(self):
        with self.assertRaises(reg.RegistryFault),reg.open_first_page_registry():
            k=(4,'registry.id');self.tree.nodes[k]=replace(self.tree.nodes[k],st_ctime_ns=2)
    def test_caller_failure_closes_all_without_repair(self):
        with self.assertRaises(InterruptedError),reg.open_first_page_registry():raise InterruptedError

if __name__=='__main__':unittest.main()
