"""Synthetic DATA/IO and integrated parent models only; never read live procfs."""
from contextlib import ExitStack
from types import SimpleNamespace
import os
import stat
import unittest
from unittest.mock import patch

from driver_reimplementation import print_child_maps as m
from driver_reimplementation.print_parent_rehearsal import OfflineController
from driver_reimplementation.print_transaction import TransactionFault, _identity
from tools import test_print_gated_parent as parent_tests

PID=456;PPID=123
IMAGE='/fixture/registry/parent-artifacts/backend'
DEV=os.makedev(8,1)


def info(ino,mode,uid=1000,size=0):
    return SimpleNamespace(st_dev=DEV,st_ino=ino,st_mode=mode,st_uid=uid,st_gid=uid,st_nlink=1,
                           st_size=size,st_mtime_ns=1,st_ctime_ns=1)

def stat_bytes(pid=PID,ppid=PPID,state=b'S',threads=1,start=900,comm=b'backend'):
    fields=[state]+[b'0']*49;fields[1]=str(ppid).encode();fields[17]=str(threads).encode();fields[19]=str(start).encode()
    return str(pid).encode()+b' ('+comm+b') '+b' '.join(fields)+b'\n'

def expected_files():
    return (m.MappedFile(IMAGE,DEV,10,16384),*(m.MappedFile(p,DEV,20+i,s) for i,(p,(s,_)) in enumerate(m.RUNTIME_FILES.items())))

def maps_bytes(files=None):
    files=expected_files() if files is None else files
    rows=[]
    for i,f in enumerate(files):
        lo=0x10000+i*0x10000
        rows.append(f'{lo:08x}-{lo+4096:08x} r-xp 00000000 {os.major(f.device):02x}:{os.minor(f.device):02x} {f.inode}   {f.path}\n')
    rows+=['70000000-70001000 rw-p 00000000 00:00 0 \n',
           '7ff00000-7ff01000 rw-p 00000000 00:00 0 [stack]\n',
           'ffff0000-ffff1000 r-xp 00000000 00:00 0 [vectors]\n']
    return ''.join(rows).encode()


class ParserTests(unittest.TestCase):
    def test_normal_is_observation_not_attestation(self):
        r=m.assess_maps(maps_bytes(),expected_files())
        self.assertEqual(r['file_mapping_counts'],[1,1,1]);self.assertEqual(r['mapping_count'],6)
        self.assertFalse(r['mapped_memory_verified']);self.assertEqual(r['authorization'],'not-established')

    def test_stat_comm_and_volatile_counters(self):
        a=stat_bytes(comm=b'odd ) ( name');b=a.replace(b') S ',b') R ')
        self.assertEqual(m.parse_stat(a,pid=PID,ppid=PPID),m.parse_stat(b,pid=PID,ppid=PPID))

    def test_stat_rejects_other_lifetime_or_parent_or_threads(self):
        for b in (stat_bytes(pid=457),stat_bytes(ppid=124),stat_bytes(threads=2),stat_bytes(start=0),
                  stat_bytes(state=b'Z'),stat_bytes(comm=b'bad\ncomm'),stat_bytes()[:-1],b'x'*4097):
            with self.subTest(data=b[:40]),self.assertRaises(TransactionFault):m.parse_stat(b,pid=PID,ppid=PPID)

    def test_unknown_deleted_and_anonymous_executable(self):
        raw=maps_bytes()
        for b in (raw.replace(IMAGE.encode(),b'/other/lib.so'),raw.replace(IMAGE.encode(),IMAGE.encode()+b' (deleted)'),
                  raw.replace(b'70001000 rw-p',b'70001000 r-xp'),raw.replace(b'[stack]',b'[anon:unknown]'),
                  raw.replace(IMAGE.encode(),b'/memfd:thing (deleted)')):
            with self.subTest(data=b[:100]),self.assertRaises(TransactionFault):m.assess_maps(b,expected_files())

    def test_mapping_identity_and_permissions(self):
        raw=maps_bytes()
        for b in (raw.replace(b' 10 ',b' 11 ',1),raw.replace(b'08:01',b'08:02',1),
                  raw.replace(b'r-xp',b'rwxp',1),raw.replace(b'r-xp',b'r-xs',1),raw.replace(b'r-xp',b'r--p',1)):
            with self.assertRaises(TransactionFault):m.assess_maps(b,expected_files())

    def test_ranges_offset_and_missing_roles(self):
        raw=maps_bytes()
        for b in (raw.replace(b'00010000-',b'00010001-',1),raw.replace(b'00011000',b'00010000',1),
                  raw.replace(b'00020000-',b'00010000-',1),raw.replace(b'00000000 08:01',b'00100000 08:01',1),
                  b'\n'.join(raw.split(b'\n')[1:])):
            with self.assertRaises(TransactionFault):m.assess_maps(b,expected_files())

    def test_bounds_encoding_and_special_mapping(self):
        raw=maps_bytes()
        for b in (raw[:-1],raw+b'x'*65536,raw.replace(b'[stack]',b'\xff'),raw.replace(b'ffff1000',b'ffff2000'),
                  raw.replace(b'[vectors]',b'[vdso]\nffff2000-ffff3000 r-xp 00000000 00:00 0 [vdso]'),
                  raw.replace(b'[stack]',b'x'*1537)):
            with self.assertRaises(TransactionFault):m.assess_maps(b,expected_files())

    def test_expected_catalog_shape(self):
        files=expected_files()
        for expected in (list(files),files[:2],(files[0],files[0],files[2]),
                         (m.MappedFile('/bad path',DEV,10,16384),*files[1:])):
            with self.assertRaises(TransactionFault):m.assess_maps(maps_bytes(),expected)


class ReaderModel:
    """Fake procfs syscalls, not a proc fixture passed off as Linux evidence."""
    def __init__(self,mode='normal'):
        self.mode=mode;self.next=100;self.opened={};self.closed=[];self.reads=[];self.names=[]
        self.maps_opens=0;self.stat_opens=0;self.exe_stats=0
        self.infos={'/proc':info(1,stat.S_IFDIR|0o555,0),str(PID):info(2,stat.S_IFDIR|0o555),
                    'stat':info(3,stat.S_IFREG|0o444),'maps':info(4,stat.S_IFREG|0o444),
                    'exe':info(10,stat.S_IFREG|0o500,size=16384)}
        self.owner=OfflineController.__new__(OfflineController)
        o=self.owner;o._failed=o._stop=False;o._stage='checks';o._descriptors=[];o._acquisition_unknown=o._close_uncertain=False
        o._ledger=o._root=None;o._lane='linux';o._spawn_returned=True;o._pid=PID;o._child=SimpleNamespace(pid=PID)
        o._channel=SimpleNamespace(status=lambda:SimpleNamespace(ready_packet_and_eof_observed=True,child_pid_reported_by_caller=PID,
                                          failed=False,stop_requested=False,decision_write_attempted=False))
        o._policy={'registry_path':'/fixture/registry'};o._image=SimpleNamespace(number=500);o._image_identity=_identity(self.infos['exe'])
        o._runtime_observations={}
        for i,(p,(s,h)) in enumerate(m.RUNTIME_FILES.items()):
            o._runtime_observations[p]=dict(bytes=s,sha256=h,identity=_identity(info(20+i,stat.S_IFREG|0o755,0,s)))

    def open(self,name,flags,*,dir_fd=None):
        self.names.append(name)
        if name not in self.infos or name=='exe':raise AssertionError('unapproved open '+str(name))
        if name=='maps' and self.mode=='denied':raise PermissionError('synthetic denial')
        if name=='maps':self.maps_opens+=1
        if name=='stat':self.stat_opens+=1
        raw=b''
        if name=='maps':
            raw=maps_bytes()
            if self.mode=='maps-change' and self.maps_opens==2:raw=raw.replace(b'70001000',b'70002000')
            if self.mode=='oversize':raw=b'x'*(m.MAX_MAPS+1)
        elif name=='stat':raw=stat_bytes(start=901 if self.mode=='start-change' and self.stat_opens==2 else 900)
        fd=self.next;self.next+=1;self.opened[fd]=[name,raw,0];return fd

    def fstat(self,fd):return self.infos['exe'] if fd==500 else self.infos[self.opened[fd][0]]
    def stat(self,name,*,dir_fd=None,follow_symlinks=True):
        if name=='exe':
            if not follow_symlinks:raise AssertionError('exe metadata requires magic-link following')
            self.exe_stats+=1
            if self.mode=='exe-change' and self.exe_stats==2:
                return SimpleNamespace(**(vars(self.infos['exe'])|{'st_ino':11}))
        return self.infos[name]
    def read(self,fd,n):
        self.reads.append((self.opened[fd][0],n))
        name,data,offset=self.opened[fd]
        if self.mode=='stop-read':self.owner.request_stop()
        if self.mode=='short-reads':n=1
        block=data[offset:offset+n];self.opened[fd][2]+=len(block);return block
    def close(self,fd):
        if fd in self.closed:raise AssertionError('close retried')
        self.closed.append(fd)
        if self.mode=='close-loss' and self.opened[fd][0]=='maps':raise OSError('model lost close return')
    def patches(self):
        stack=ExitStack()
        for name,fn in (('open',self.open),('fstat',self.fstat),('stat',self.stat),('read',self.read),('close',self.close),
                        ('getpid',lambda:PPID),('geteuid',lambda:1000)):
            stack.enter_context(patch.object(m.os,name,side_effect=fn))
        stack.enter_context(patch.object(m.platform,'system',return_value='Linux'))
        return stack


class ReaderTests(unittest.TestCase):
    def check(self,mode):
        system=ReaderModel(mode)
        with system.patches():
            with self.assertRaises((TransactionFault,OSError)):m.observe_known_child(system.owner)
        self.assertEqual(set(system.closed),set(system.opened));self.assertEqual(len(system.closed),len(set(system.closed)))
        return system

    def test_normal_reads_only_fixed_child_metadata(self):
        system=ReaderModel()
        with system.patches():r=m.observe_known_child(system.owner)
        self.assertEqual(system.names,['/proc',str(PID),'stat','maps','maps','stat'])
        self.assertEqual(r['start_ticks'],900);self.assertFalse(r['production_authorized'])
        self.assertFalse(r['continuous_identity_proven']);self.assertEqual(set(system.closed),set(system.opened))
        self.assertTrue(all(s[1]<=4096 for s in system.reads))

    def test_permission_denied_no_fallback(self):
        s=self.check('denied');self.assertEqual(s.names,['/proc',str(PID),'stat','maps'])
        self.assertTrue(s.owner._acquisition_unknown)
    def test_maps_change(self):self.check('maps-change')
    def test_start_time_change(self):self.check('start-change')
    def test_exe_change(self):self.check('exe-change')
    def test_byte_bound(self):self.check('oversize')
    def test_call_bound(self):
        s=self.check('short-reads');self.assertEqual(len(s.reads),m.MAX_READS)
    def test_stop_during_read(self):self.check('stop-read')
    def test_close_error_still_attempts_all_remaining_closes(self):
        s=self.check('close-loss');self.assertTrue(s.owner._close_uncertain)
    def test_not_linux_or_not_ready_never_opens(self):
        s=ReaderModel();s.owner._lane='darwin'
        with s.patches(),self.assertRaises(TransactionFault):m.observe_known_child(s.owner)
        self.assertEqual(s.names,[])
        s=ReaderModel();s.owner._channel.status=lambda:SimpleNamespace(ready_packet_and_eof_observed=False)
        with s.patches(),self.assertRaises(TransactionFault):m.observe_known_child(s.owner)
        self.assertEqual(s.names,[])


class ParentIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.h=parent_tests.ModelTests('runTest');self.h.setUp();self.addCleanup(self.h.doCleanups);self.h.use_linux_model()
    def run_parent(self,side_effect):
        h=self.h
        with h.model(),patch.object(h.c,'_child_mapping_observation',side_effect=side_effect):
            r=h.c.run(bundle=h.bundle,build=h.build)
        self.assertEqual(h.spawns,1);self.assertEqual(h.waits,1)
        self.assertEqual(r['channel']['pending_known_descriptors'],0)
        return r
    def test_matching_two_observations_allow_fake_only(self):
        facts=dict(model=True,maps_sha256='a'*64,start_ticks=1)
        r=self.run_parent([facts,facts]);self.assertEqual(r['status'],'fake-normal-observed')
        self.assertFalse(r['running_image_attested']);self.assertFalse(r['production_authorized'])
    def test_first_observation_failure_denies_before_intent(self):
        r=self.run_parent(PermissionError('model inaccessible proc'))
        self.assertEqual(r['status'],'unknown');self.assertEqual(r['child_returncode'],125)
        self.assertFalse(r['decision_intent_checkpoint_returned']);self.assertFalse(r['channel']['decision_write_attempted'])
    def test_second_observation_failure_denies_after_intent(self):
        r=self.run_parent([{'model':True},TransactionFault('model maps change')])
        self.assertTrue(r['decision_intent_checkpoint_returned']);self.assertFalse(r['channel']['decision_write_attempted'])
        self.assertEqual(r['child_returncode'],125)
    def test_different_successful_observation_still_denies(self):
        r=self.run_parent([{'model':True,'maps_sha256':'a'*64},{'model':True,'maps_sha256':'b'*64}])
        self.assertTrue(r['decision_intent_checkpoint_returned']);self.assertFalse(r['channel']['decision_write_attempted'])
        self.assertEqual(r['status'],'unknown');self.assertEqual(r['child_returncode'],125)

if __name__=='__main__':unittest.main()
