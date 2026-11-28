"""Real temp-tree syscalls with modeled host/uid/chown; never use actual /var/lib."""
from contextlib import contextmanager
import errno
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from driver_reimplementation import print_first_page_registry as reader
from tools import print_first_page_provision as admin


class LocalTree:
    O_RDONLY, O_RDWR, O_DIRECTORY = os.O_RDONLY, os.O_RDWR, os.O_DIRECTORY
    O_CLOEXEC, O_NOFOLLOW, O_NONBLOCK = os.O_CLOEXEC, os.O_NOFOLLOW, os.O_NONBLOCK
    O_CREAT, O_EXCL = os.O_CREAT, os.O_EXCL
    path = os.path
    names = ('var','lib','m1136-first-page','registry','registry.id','renew.once')

    def __init__(self, base):
        self.base = Path(base); (self.base/'var/lib').mkdir(parents=True)
        self.anchor = self.base/'var/lib/m1136-first-page'
        self.fds = {}; self.owners = {}; self.events = []; self.uid = 0
        self.after = lambda event: None
        self.write_count = None

    def uname(self): return SimpleNamespace(sysname='Linux', nodename='printpi', machine='armv6l')
    def getuid(self): return self.uid
    geteuid = getgid = getegid = getuid

    def event(self, label):
        self.events.append(label); self.after(label)

    def name(self, parent, name):
        if parent is None and name == '/': return self.base
        if parent not in self.fds or name not in self.names: raise AssertionError('outside fixture')
        return name

    def info(self, s):
        uid,gid = self.owners.get((s.st_dev,s.st_ino), (0,0))
        return SimpleNamespace(**{k:getattr(s,k) for k in (
            'st_dev','st_ino','st_mode','st_nlink','st_size','st_ctime_ns','st_mtime_ns')},
            st_uid=uid,st_gid=gid)

    def mkdir(self, name, mode, *, dir_fd):
        os.mkdir(self.name(dir_fd,name),mode,dir_fd=dir_fd); self.event('mkdir:'+name)

    def open(self, name, flags, mode=0o600, *, dir_fd):
        fd = os.open(self.name(dir_fd,name),flags,mode,dir_fd=dir_fd)
        self.fds[fd] = name
        return fd

    def close(self, fd):
        name = self.fds.pop(fd); os.close(fd); self.event('close:'+name)

    def stat(self, name, *, dir_fd, follow_symlinks):
        if follow_symlinks: raise AssertionError('follow')
        return self.info(os.stat(self.name(dir_fd,name),dir_fd=dir_fd,follow_symlinks=False))

    def fstat(self, fd): return self.info(os.fstat(fd))
    def fsync(self, fd): os.fsync(fd); self.event('sync:'+self.fds[fd])
    def pread(self, fd, n, off): return os.pread(fd,n,off)

    def write(self, fd, raw):
        n=os.write(fd,raw[:self.write_count]); self.event('write:'+self.fds[fd]); return n

    def fchown(self, fd, uid, gid):
        if (self.fds[fd],uid,gid)!=('registry',1000,1000): raise AssertionError('unexpected chown')
        s=os.fstat(fd); self.owners[(s.st_dev,s.st_ino)] = (uid,gid); self.event('chown:registry')

    def fchmod(self, fd, mode):
        os.fchmod(fd,mode); self.event('chmod:'+self.fds[fd])


@contextmanager
def fixture():
    with tempfile.TemporaryDirectory() as work:
        t = LocalTree(work)
        with patch.object(admin,'os',t), patch.object(reader,'os',t):
            try: yield t
            finally:
                if t.fds:
                    for fd in t.fds: os.close(fd)
                    raise AssertionError('known fd leak')


class Provision(unittest.TestCase):
    def borrow(self, t):
        with patch.object(t,'uid',1000), reader.open_first_page_registry() as (root,check):
            check(); s=os.fstat(root); return s.st_dev,s.st_ino

    def test_created_tree_matches_existing_consumer(self):
        with fixture() as t:
            result=admin.provision()
            self.assertEqual(result['result'],'provision-calls-returned')
            self.assertFalse(result['execution_authorized']); self.assertFalse(result['attempt_reserved'])
            self.assertEqual(self.borrow(t),(result['registry_dev'],result['registry_ino']))
            self.assertEqual(sorted(p.name for p in t.anchor.iterdir()),['registry','registry.id'])
            self.assertEqual(list((t.anchor/'registry').iterdir()),[])
            self.assertEqual(stat.S_IMODE(t.anchor.stat().st_mode),0o755)
            self.assertEqual(stat.S_IMODE((t.anchor/'registry.id').stat().st_mode),0o444)

    def test_prior_consumption_never_adopted_or_repaired(self):
        with fixture() as t:
            admin.provision(); marker=t.anchor/'registry/parent.once'; marker.write_bytes(b'consumed')
            t.events.clear()
            with self.assertRaises(FileExistsError): admin.provision()
            self.assertEqual(marker.read_bytes(),b'consumed'); self.assertEqual(t.events,['close:lib','close:var','close:/'])

    def test_existing_link_or_partial_anchor_untouched(self):
        for kind in ('link','partial','file'):
            with self.subTest(kind=kind), fixture() as t:
                if kind=='link': t.anchor.symlink_to(t.base, target_is_directory=True)
                elif kind=='partial': t.anchor.mkdir(mode=0o700)
                else: t.anchor.touch()
                before=t.anchor.lstat()
                with self.assertRaises(FileExistsError): admin.provision()
                self.assertEqual(before.st_ctime_ns,t.anchor.lstat().st_ctime_ns)
                self.assertFalse((t.base/'registry.id').exists())

    def test_consumer_refuses_before_publication(self):
        with fixture() as t:
            tried=[]
            def after(label):
                if label=='sync:m1136-first-page' and not tried:
                    tried.append(True)
                    with self.assertRaises(reader.RegistryFault): self.borrow(t)
            t.after=after; admin.provision(); self.assertEqual(tried,[True])

    def test_short_write_leaves_private_residue(self):
        with fixture() as t:
            t.write_count=7
            with self.assertRaisesRegex(admin.ProvisionFault,'short stamp'): admin.provision()
            self.assertEqual((t.anchor/'registry.id').stat().st_size,7)
            self.assertEqual(stat.S_IMODE(t.anchor.stat().st_mode),0o700)
            with self.assertRaises(reader.RegistryFault): self.borrow(t)

    def test_fault_after_each_mutation_sync_and_close(self):
        # Actual mutations, then throw instead of returning. Even after visible
        # publication and successful final close, no admin success is inferred.
        with fixture() as t: admin.provision(); order=t.events.copy()
        expected=['mkdir:m1136-first-page','sync:lib','mkdir:registry','chown:registry','sync:registry',
                  'write:registry.id','chmod:registry.id','sync:registry.id','close:registry.id',
                  'sync:m1136-first-page','chmod:m1136-first-page','sync:m1136-first-page','sync:lib',
                  'close:registry','close:m1136-first-page','close:lib','close:var','close:/']
        self.assertEqual(order,expected)
        for i,label in enumerate(order):
            with self.subTest(i=i,label=label), fixture() as t:
                def after(event):
                    if len(t.events)==i+1: raise OSError(errno.EIO,'injected lost return')
                t.after=after
                with self.assertRaises(OSError): admin.provision()
                self.assertFalse(t.fds); self.assertTrue(all(x.startswith('close:') for x in t.events[i+1:]))
                t.after=lambda _: None
                if i < order.index('chmod:m1136-first-page'):
                    with self.assertRaises(reader.RegistryFault): self.borrow(t)
                else: self.borrow(t)  # material may look valid despite admin failure
                with self.assertRaises(FileExistsError): admin.provision()

    def test_wrong_identity_untrusted_or_linked_ancestor(self):
        for case in ('user','writable','link'):
            with self.subTest(case=case), fixture() as t:
                var=t.base/'var'
                if case=='user': t.uid=1000
                elif case=='writable': var.chmod(0o777)
                else: var.rename(t.base/'other'); var.symlink_to('other',target_is_directory=True)
                with self.assertRaises((admin.ProvisionFault,OSError)): admin.provision()
                self.assertFalse(any(x.startswith('mkdir:') for x in t.events))

    def test_ancestor_replaced_mid_install(self):
        with fixture() as t:
            def after(label):
                if label=='sync:lib':
                    (t.base/'var/lib').rename(t.base/'var/old'); (t.base/'var/lib').mkdir()
            t.after=after
            with self.assertRaisesRegex(admin.ProvisionFault,'identity changed'): admin.provision()
            self.assertEqual(t.events.count('mkdir:registry'),0)
            self.assertTrue((t.base/'var/old/m1136-first-page').is_dir()); self.assertFalse(t.anchor.exists())


if __name__=='__main__': unittest.main()
