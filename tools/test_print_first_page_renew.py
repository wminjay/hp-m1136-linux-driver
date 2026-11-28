"""Local temporary filesystem only; modeled root/host/no-replace/process facts.

No Pi connection, privilege change, real /var/lib, service or device operation.
Linux renameat2 itself remains a separate platform check. Byte fixtures are the
already preserved, known zero-transport refusal; no current grant is produced.
"""
from contextlib import contextmanager, ExitStack
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import print_first_page_renew as renewal
from tools import print_first_page_provision as provision
from driver_reimplementation import print_first_page_registry as reader
from tools.test_print_first_page_provision import LocalTree

ROOT=Path(__file__).resolve().parents[1]
ROOT_RECEIPTS=ROOT/'analysis/reimplementation/print-usb/first-page-window-receipt/20261126-024920-716d60/received'
PARENT_RECEIPTS=ROOT/'analysis/reimplementation/print-usb/first-page-execution/20261126-023634-0c7977/received/registry'


class Tree(LocalTree):
    def __init__(self,base):
        super().__init__(base);self.mapping=False;self.old_key=self.new_key=None
        self.names=(*self.names,*renewal.ANCHOR_FILES,*renewal.REGISTRY_FILES,renewal.ARCHIVE)

    def info(self,s):
        value=super().info(s)
        if self.mapping:
            value.st_dev=renewal.OLD_DEV
            if (s.st_dev,s.st_ino)==self.old_key:value.st_ino=renewal.OLD_INO
            elif (s.st_dev,s.st_ino)==self.new_key:value.st_ino=renewal.OLD_INO+1
        return value

    def listdir(self,fd):
        if fd not in self.fds:raise AssertionError('unknown directory')
        return os.listdir(fd)

    def mkdir(self,name,mode,*,dir_fd):
        os.mkdir(self.name(dir_fd,name),mode,dir_fd=dir_fd)
        if self.mapping and name=='registry':
            s=os.stat(name,dir_fd=dir_fd);self.new_key=(s.st_dev,s.st_ino)
        self.event('mkdir:'+name)

    def move(self,source,name,target):
        self.name(source,name);self.name(target,name)
        try:os.stat(name,dir_fd=target,follow_symlinks=False)
        except FileNotFoundError:pass
        else:raise FileExistsError(name)
        os.rename(name,name,src_dir_fd=source,dst_dir_fd=target)
        self.event('rename:'+name)


@contextmanager
def fixture():
    with tempfile.TemporaryDirectory() as work,ExitStack() as stack:
        t=Tree(work)
        for module in (provision,reader,renewal):stack.enter_context(patch.object(module,'os',t))
        provision.provision()
        s=(t.anchor/'registry').stat();t.old_key=(s.st_dev,s.st_ino);t.mapping=True
        for names,base,destination in ((renewal.ANCHOR_FILES,ROOT_RECEIPTS,t.anchor),
                                       (renewal.REGISTRY_FILES,PARENT_RECEIPTS,t.anchor/'registry')):
            for name,(size,uid,mode,pin) in names.items():
                data=(base/name).read_bytes()
                if len(data)!=size or hashlib.sha256(data).hexdigest()!=pin:raise AssertionError('preserved fixture mismatch')
                leaf=destination/name
                if leaf.exists():leaf.chmod(0o600)
                leaf.write_bytes(data);leaf.chmod(mode)
                s=leaf.stat();t.owners[(s.st_dev,s.st_ino)]=(uid,uid)
        stack.enter_context(patch.object(renewal,'no_replace_function',return_value=t.move))
        stack.enter_context(patch.object(renewal,'retirement'))
        t.events.clear()
        try:yield t
        finally:
            if t.fds:
                for fd in t.fds:os.close(fd)
                raise AssertionError('known fd leak')


def invoke():return renewal.renew(reviewed_case_sha256=hashlib.sha256(renewal.case_bytes()).hexdigest())


def assert_preserved(test,t):
    archive=t.anchor/renewal.ARCHIVE
    for name,(_,_,_,pin) in renewal.ANCHOR_FILES.items():
        candidates=[p for p in (t.anchor/name,archive/name) if p.exists() and p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==pin]
        test.assertEqual(len(candidates),1,name)
    for name,(_,_,_,pin) in renewal.REGISTRY_FILES.items():
        candidates=[p for p in (t.anchor/'registry'/name,archive/'registry'/name) if p.exists()]
        test.assertEqual(len(candidates),1,name);test.assertEqual(hashlib.sha256(candidates[0].read_bytes()).hexdigest(),pin)


class Renewal(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith('linux'),'Linux renameat2 platform test; no root directory or privilege')
    def test_real_no_replace_primitive_only_with_owned_temporary_files(self):
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory);(base/'source').mkdir();(base/'target').mkdir()
            source=os.open(base/'source',os.O_RDONLY|os.O_DIRECTORY)
            target=os.open(base/'target',os.O_RDONLY|os.O_DIRECTORY)
            try:
                move=renewal.no_replace_function()
                (base/'source/registry.id').write_bytes(b'owned temporary source')
                (base/'target/registry.id').write_bytes(b'existing temporary target')
                with self.assertRaises(FileExistsError):move(source,'registry.id',target)
                self.assertEqual((base/'source/registry.id').read_bytes(),b'owned temporary source')
                self.assertEqual((base/'target/registry.id').read_bytes(),b'existing temporary target')
                # Use a second fixed allowed leaf, rather than removing/replacing
                # the collision whose preservation is the property under test.
                (base/'source/approval').write_bytes(b'another owned temporary file')
                move(source,'approval',target)
                self.assertFalse((base/'source/approval').exists())
                self.assertEqual((base/'target/approval').read_bytes(),b'another owned temporary file')
            finally:
                try:os.close(target)
                finally:os.close(source)

    def test_archives_all_old_records_and_creates_distinct_empty_epoch(self):
        with fixture() as t:
            old=(t.anchor/'registry').stat();result=invoke();archive=t.anchor/renewal.ARCHIVE
            self.assertEqual(result['result'],'known-denial-epoch-renewal-calls-returned')
            self.assertEqual((result['old_registry_ino'],result['new_registry_ino']),(131774,131775))
            self.assertEqual((archive/'registry').stat().st_ino,old.st_ino);self.assertNotEqual((t.anchor/'registry').stat().st_ino,old.st_ino)
            self.assertEqual(set(p.name for p in archive.iterdir()),{'registry',*renewal.ANCHOR_FILES,'renew.once'})
            self.assertEqual(list((t.anchor/'registry').iterdir()),[]);assert_preserved(self,t)
            self.assertFalse((t.anchor/'renew.once').exists());self.assertTrue((archive/'renew.once').is_file())
            with patch.object(t,'uid',1000),reader.open_first_page_registry() as (fd,check):
                check();self.assertEqual((t.fstat(fd).st_dev,t.fstat(fd).st_ino),(45826,131775))
            self.assertFalse(result['execution_authorized']);self.assertFalse(result['approval_issued'])
            self.assertFalse(result['device_opened']);self.assertFalse(result['services_modified'])

    def test_same_case_cannot_be_run_again_or_adopt_an_existing_archive(self):
        with fixture() as t:
            invoke();t.events.clear()
            with self.assertRaises(renewal.RenewalFault):invoke()
            self.assertFalse(any(e.startswith(('write:','mkdir:','rename:','sync:','chown:')) for e in t.events))
            assert_preserved(self,t)

    def test_external_case_pin_checked_before_any_filesystem_action(self):
        with fixture() as t:
            with self.assertRaisesRegex(renewal.RenewalFault,'reviewed fixed case'):
                renewal.renew(reviewed_case_sha256='0'*64)
            self.assertFalse(t.events)

    def test_unknown_or_partial_namespace_cannot_be_renewed(self):
        for leaf in ('renew.once','unexpected.pjt',renewal.ARCHIVE):
            with self.subTest(leaf=leaf),fixture() as t:
                target=t.anchor/'registry'/leaf if leaf=='unexpected.pjt' else t.anchor/leaf
                target.write_bytes(b'unknown prior record')
                with self.assertRaises(renewal.RenewalFault):invoke()
                self.assertEqual(target.read_bytes(),b'unknown prior record')
                self.assertFalse(any(e.startswith(('write:','mkdir:','rename:','sync:','chown:')) for e in t.events))

    def test_changed_protected_or_parent_record_fails_before_consumption(self):
        for base,leaf in (('anchor','window.once'),('anchor','approval'),('registry','parent.control'),('registry','admission.intent')):
            with self.subTest(base=base,leaf=leaf),fixture() as t:
                path=(t.anchor if base=='anchor' else t.anchor/'registry')/leaf
                original_mode=stat.S_IMODE(path.stat().st_mode)
                path.chmod(0o600);raw=bytearray(path.read_bytes());raw[-1]^=1;path.write_bytes(raw);path.chmod(original_mode)
                with self.assertRaises(renewal.RenewalFault):invoke()
                self.assertFalse((t.anchor/'renew.once').exists())

    def test_symlink_and_multiple_links_are_not_followed_or_repaired(self):
        for kind in ('symlink','hardlink'):
            with self.subTest(kind=kind),fixture() as t:
                path=t.anchor/'approval'
                if kind=='symlink':path.unlink();path.symlink_to('registry.id')
                else:os.link(path,t.base/'extra-link')
                with self.assertRaises(renewal.RenewalFault):invoke()
                self.assertFalse((t.anchor/'renew.once').exists())

    def test_live_original_process_or_not_expired_grant_blocks_before_mutation(self):
        with fixture() as t,patch.object(renewal,'retirement',side_effect=renewal.RenewalFault('not retired')):
            with self.assertRaisesRegex(renewal.RenewalFault,'not retired'):invoke()
            self.assertFalse((t.anchor/'renew.once').exists());assert_preserved(self,t)

    def test_no_renameat2_support_consumes_nothing(self):
        with fixture() as t,patch.object(renewal,'no_replace_function',side_effect=AttributeError('not available')):
            with self.assertRaises(AttributeError):invoke()
            self.assertFalse(t.events)

    def test_short_intent_write_leaves_consumed_marker_without_moving_history(self):
        with fixture() as t:
            t.write_count=7
            with self.assertRaisesRegex(renewal.RenewalFault,'short renewal intent'):invoke()
            self.assertEqual((t.anchor/'renew.once').stat().st_size,7)
            self.assertFalse((t.anchor/renewal.ARCHIVE).exists());assert_preserved(self,t)

    def test_lost_move_return_never_attempts_a_second_move_or_rolls_back(self):
        with fixture() as t:
            def fail(event):
                if event=='rename:registry':raise OSError('lost rename return')
            t.after=fail
            with self.assertRaises(OSError):invoke()
            t.after=lambda _:None
            self.assertEqual([e for e in t.events if e.startswith('rename:')],['rename:registry'])
            self.assertTrue((t.anchor/'renew.once').is_file());assert_preserved(self,t)

    def test_failure_after_each_mutation_sync_and_close_preserves_old_data_and_closes_known_fds(self):
        with fixture() as t:invoke();order=t.events.copy()
        for index,label in enumerate(order):
            with self.subTest(index=index,label=label),fixture() as t:
                def fail(event):
                    if len(t.events)==index+1:raise OSError('injected lost syscall return')
                t.after=fail
                with self.assertRaises(OSError):invoke()
                self.assertFalse(t.fds)
                self.assertTrue(all(e.startswith('close:') for e in t.events[index+1:]))
                t.after=lambda _:None;assert_preserved(self,t)
                if (t.anchor/'renew.once').exists() or (t.anchor/renewal.ARCHIVE).exists():
                    with self.assertRaises((renewal.RenewalFault,FileExistsError,FileNotFoundError)):invoke()

    def test_pending_marker_blocks_even_a_materially_complete_fresh_root(self):
        with fixture() as t:
            original=t.move
            def move(source,name,target):
                if name==renewal.MARKER:raise OSError('final publication unavailable')
                original(source,name,target)
            with patch.object(renewal,'no_replace_function',return_value=move):
                with self.assertRaises(OSError):invoke()
            with patch.object(t,'uid',1000),self.assertRaisesRegex(reader.RegistryFault,'renewal'):
                with reader.open_first_page_registry():self.fail('pending epoch became usable')
            self.assertEqual(list((t.anchor/'registry').iterdir()),[]);assert_preserved(self,t)

    def test_marker_appearing_during_an_existing_borrow_invalidates_recheck(self):
        with fixture() as t,patch.object(t,'uid',1000),self.assertRaisesRegex(reader.RegistryFault,'renewal'):
            with reader.open_first_page_registry() as (_fd,check):
                (t.anchor/'renew.once').write_bytes(b'new administration intent')
                check()

    def test_ancestor_replacement_blocks_further_mutations(self):
        with fixture() as t:
            def tamper(event):
                if event=='sync:renew.once':
                    (t.base/'var/lib').rename(t.base/'var/old-lib');(t.base/'var/lib').mkdir()
            t.after=tamper
            with self.assertRaisesRegex(renewal.RenewalFault,'ancestor changed'):invoke()
            self.assertFalse(any(e.startswith('rename:') for e in t.events))

    def test_archive_name_replacement_blocks_the_next_move(self):
        with fixture() as t:
            def tamper(event):
                if event=='rename:registry':
                    (t.anchor/renewal.ARCHIVE).rename(t.anchor/'other-archive')
                    (t.anchor/renewal.ARCHIVE).mkdir(mode=0o700)
            t.after=tamper
            with self.assertRaisesRegex(renewal.RenewalFault,'archive name'):invoke()
            self.assertEqual([e for e in t.events if e.startswith('rename:')],['rename:registry'])
            self.assertTrue((t.anchor/'other-archive/registry/parent.once').is_file())
            self.assertTrue((t.anchor/'renew.once').is_file())

    def test_replaced_completion_marker_is_never_published(self):
        with fixture() as t:
            changed=False
            def tamper(event):
                nonlocal changed
                if event=='close:renew.once' and not changed:
                    changed=True
                    (t.anchor/'renew.once').rename(t.anchor/'other-marker')
                    (t.anchor/'renew.once').write_bytes(b'replaced marker')
            t.after=tamper
            with self.assertRaisesRegex(renewal.RenewalFault,'publication marker changed'):invoke()
            self.assertNotIn('rename:renew.once',t.events)
            self.assertTrue((t.anchor/'renew.once').exists());assert_preserved(self,t)

    def test_retirement_requires_expiry_and_checks_only_original_processes_on_same_boot(self):
        grant=list(renewal.GRANT.unpack((ROOT_RECEIPTS/'approval').read_bytes()))
        boot=b'11111111-2222-3333-4444-555555555555\n';grant[5]=hashlib.sha256(boot[:-1]).digest()
        for now,accepted in ((grant[10]-1,False),(grant[10],True)):
            clock=SimpleNamespace(CLOCK_BOOTTIME=7,clock_gettime_ns=lambda _clock:now)
            with self.subTest(now=now),patch('builtins.open',return_value=io.BytesIO(boot)),\
                 patch.object(renewal,'time',clock),patch.object(renewal,'retired_process') as proc:
                if accepted:
                    renewal.retirement(grant);self.assertEqual(proc.call_count,2)
                else:
                    with self.assertRaises(renewal.RenewalFault):renewal.retirement(grant)
                    proc.assert_not_called()


if __name__=='__main__':unittest.main()
