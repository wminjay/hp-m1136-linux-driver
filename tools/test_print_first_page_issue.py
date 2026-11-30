"""Real temporary-file publication with explicit host/process/window models.

No actual /var/lib, root invocation, service changes, device or live grant.
"""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from driver_reimplementation import print_first_page_authority as wire
from driver_reimplementation import print_first_page_scope as policy
from driver_reimplementation import print_first_page_prelaunch as page
from tools import print_first_page_issue as issuer
from tools import print_first_page_provision as provision
from tools.test_print_first_page_provision import fixture as tree_fixture
from tools.test_print_first_page_inputs import BUNDLE


@contextmanager
def fixture():
    with tree_fixture() as tree:
        provision.provision()
        tree.names=(*tree.names,'parent.once','approval')
        root=os.open(tree.anchor/'registry',os.O_RDONLY|os.O_DIRECTORY)
        try:
            s=os.fstat(root)
            fixed=page.VerifiedJob((BUNDLE/'manifest.json').read_bytes(),(BUNDLE/'offline-only.job').read_bytes(),page.MANIFEST,page.JOB,2807)
            prepared=page._bind(fixed,root,page.NativeTarget(1,4,(1,3),'000000000QHDAGR6PR1a',5000,20000),hashlib.sha256(b'model only').digest())
        finally:os.close(root)
        seal=tree.anchor/'registry/parent.once'; seal.write_bytes(prepared.record); seal.chmod(0o600)
        seal_info=seal.stat(); tree.owners[(seal_info.st_dev,seal_info.st_ino)]=(1000,1000)
        scope=policy.make_scope(current_address=4,registry_dev=s.st_dev,registry_ino=s.st_ino)
        session=hashlib.sha256(b'unit session').digest()
        ready=wire.ready_packet(child_pid=333,parent_pid=222,registry_dev=s.st_dev,registry_ino=s.st_ino,capsule=prepared.capsule,session=session)
        grant=wire.Grant(hashlib.sha256(prepared.capsule).digest(),bytes.fromhex(policy.BACKEND),session,
                         hashlib.sha256(scope).digest(),b'b'*32,222,1000,999,1000,1_000_000_000,s.st_dev,s.st_ino).encode()
        candidate=dict(parent=(222,1,999),child=(333,222,1111),registry=(s.st_dev,s.st_ino),
                       plan=hashlib.sha256(prepared.capsule).digest(),session=session,build=bytes.fromhex(policy.BACKEND))
        tree.events.clear()
        with patch.object(issuer,'os',tree), patch.object(issuer,'time',SimpleNamespace(CLOCK_BOOTTIME=7,clock_gettime_ns=lambda _:2000)),\
             patch.object(issuer,'boot_digest',return_value=b'b'*32) as boot,\
             patch.object(issuer,'child_context',return_value=candidate) as child,\
             patch.object(issuer,'paused_units',return_value=b'paused') as units,\
             patch.object(issuer,'device_holders',return_value={'processes':7}) as census:
            state=SimpleNamespace(tree=tree,scope=scope,capsule=prepared.capsule,ready=ready,grant=grant,
                                  pin=hashlib.sha256(scope).hexdigest(),candidate=candidate,boot=boot,child=child,units=units,census=census)
            yield state


def invoke(f,**changes):
    args=dict(scope_bytes=f.scope,capsule=f.capsule,grant=f.grant,ready=f.ready,approved_scope_sha256=f.pin)
    args.update(changes)
    return issuer.issue(**args)


class Issue(unittest.TestCase):
    def test_pending_renewal_marker_prevents_publication(self):
        with fixture() as f:
            (f.tree.anchor/'renew.once').write_bytes(b'unknown renewal result')
            with self.assertRaisesRegex(issuer.IssueFault,'renewal'):invoke(f)
            self.assertFalse((f.tree.anchor/'approval').exists())

    def test_renewal_started_during_root_borrow_invalidates_recheck(self):
        with fixture() as f,self.assertRaisesRegex(issuer.IssueFault,'renewal'):
            scope=issuer.parse_scope(f.scope,f.pin)
            with issuer.borrow_registry(scope,f.capsule) as (_anchor,_root,check,_read):
                (f.tree.anchor/'renew.once').write_bytes(b'new administration intent')
                check()

    def test_readonly_process_observer_accepts_disk_wait_but_not_dead_or_stopped(self):
        raw=(Path(__file__).resolve().parents[1]/'tools/fixtures/print-parent-d.stat').read_bytes()
        for state in (b'R',b'S',b'D',b'T',b't',b'Z',b'X'):
            with self.subTest(state=state),patch.object(issuer,'read_file',return_value=raw.replace(b') D ',b') '+state+b' ')),\
                 patch.object(issuer.os,'stat',return_value=SimpleNamespace(st_mode=stat.S_IFDIR|0o555,st_uid=1000)):
                if state in (b'R',b'S',b'D'):self.assertEqual(issuer.process(3385),(3385,3384,22720552))
                else:
                    with self.assertRaises(issuer.IssueFault):issuer.process(3385)

    def test_quiescent_unit_arrays_require_typed_dbus_evidence(self):
        from types import SimpleNamespace
        rows='\n\n'.join('Id=%s\nLoadState=loaded\nActiveState=inactive\nSubState=dead\nJob='%n for n in issuer.UNITS)+'\n'
        reply=lambda raw:SimpleNamespace(returncode=0,stdout=raw,stderr=b'')
        for array,accepted in ((b'as 0\n',True),(b'as 1 "cups.service"\n',True),
                               (b'as 1 "unreviewed.timer"\n',False),(b'as 1\n',False)):
            with self.subTest(array=array),patch.object(issuer.subprocess,'run',side_effect=[reply(rows.encode())]+[reply(array)]*8):
                if accepted:self.assertEqual(set(__import__('json').loads(issuer.paused_units())),set(issuer.UNITS))
                else:
                    with self.assertRaises(issuer.IssueFault):issuer.paused_units()

    def test_only_opted_in_consumers_accept_complete_inactive_boot_masks(self):
        from tools import m1136_boot_mode
        masked = '\n\n'.join(f'Id={name}\nLoadState=masked\nUnitFileState=masked\n'
                             'ActiveState=inactive\nSubState=dead\nJob=' for name in issuer.UNITS)
        for rows, masked_boot, accepted in (
                (masked, False, False), (masked, True, True),
                (masked.replace('LoadState=masked', 'LoadState=loaded', 1), True, False),
                (masked.replace('ActiveState=inactive\nSubState=dead',
                                'ActiveState=active\nSubState=running', 1), True, False),
                (masked.replace('Job=', 'Job=1', 1), True, False)):
            reply = SimpleNamespace(returncode=0, stdout=rows.encode(), stderr=b'')
            with self.subTest(masked_boot=masked_boot, accepted=accepted), \
                 patch.object(issuer.subprocess, 'run', return_value=reply) as command, \
                 patch.object(m1136_boot_mode, 'check_links') as check_links:
                if accepted:
                    self.assertEqual(set(issuer.unit_states(masked_boot=True)), set(issuer.UNITS))
                    check_links.assert_called_once_with(complete=True)
                    command.assert_called_once()
                    check_links.side_effect = ValueError('Missing target link')
                    with self.assertRaisesRegex(ValueError, 'Missing target link'):
                        issuer.unit_states(masked_boot=True)
                else:
                    with self.assertRaises(issuer.IssueFault):
                        issuer.unit_states(masked_boot=masked_boot)
                    check_links.assert_not_called()

    def test_publication_matches_wire_and_never_consumes_new_print_attempt(self):
        with fixture() as f:
            result=invoke(f); leaf=f.tree.anchor/'approval'
            self.assertEqual((leaf.read_bytes(),stat.S_IMODE(leaf.stat().st_mode)),(f.grant,0o444))
            self.assertEqual(wire.parse_grant(leaf.read_bytes()).scope.hex(),f.pin)
            self.assertEqual(result['grant_sha256'],hashlib.sha256(f.grant).hexdigest())
            self.assertFalse(result['decision_sent']); self.assertFalse(result['device_opened'])
            self.assertEqual(sorted(p.name for p in (f.tree.anchor/'registry').iterdir()),['parent.once'])
            self.assertEqual(f.tree.events.count('write:approval'),1)
            self.assertLess(f.tree.events.index('sync:approval'),f.tree.events.index('close:approval'))
            self.assertEqual((f.child.call_count,f.units.call_count,f.census.call_count),(4,3,3))

    def test_existing_approval_is_never_replaced_or_repaired(self):
        with fixture() as f:
            invoke(f); before=(f.tree.anchor/'approval').read_bytes(); f.tree.events.clear()
            with self.assertRaises(FileExistsError):invoke(f)
            self.assertEqual((f.tree.anchor/'approval').read_bytes(),before)
            self.assertFalse(any(event.startswith(('write:','chmod:','sync:')) for event in f.tree.events))

    def test_existing_symlink_or_partial_file_is_untouched(self):
        for kind in ('link','partial'):
            with self.subTest(kind=kind),fixture() as f:
                leaf=f.tree.anchor/'approval'
                if kind=='link':leaf.symlink_to('registry.id')
                else:leaf.write_bytes(b'partial')
                initial=leaf.lstat()
                with self.assertRaises(FileExistsError):invoke(f)
                self.assertEqual(leaf.lstat().st_ctime_ns,initial.st_ctime_ns)

    def test_short_write_freezes_partial_approval(self):
        with fixture() as f:
            f.tree.write_count=7
            with self.assertRaisesRegex(issuer.IssueFault,'short approval'):invoke(f)
            self.assertEqual((f.tree.anchor/'approval').read_bytes(),f.grant[:7])
            f.tree.write_count=None
            with self.assertRaises(FileExistsError):invoke(f)

    def test_each_publication_sync_or_close_failure_is_not_success(self):
        with fixture() as f:invoke(f); order=f.tree.events.copy()
        # Lost returns after real syscalls, including close and all parent
        # closes. Remaining known descriptors must still be attempted once.
        for index,label in enumerate(order):
            with self.subTest(index=index,label=label),fixture() as f:
                def fail(event):
                    if len(f.tree.events)==index+1:raise OSError('injected lost return')
                f.tree.after=fail
                with self.assertRaises(OSError):invoke(f)
                self.assertFalse(f.tree.fds)
                self.assertTrue(all(e.startswith('close:') for e in f.tree.events[index+1:]))
                f.tree.after=lambda _:None
                if (f.tree.anchor/'approval').exists():
                    with self.assertRaises(FileExistsError):invoke(f)

    def test_reviewed_scope_pin_is_independent(self):
        with fixture() as f:
            with self.assertRaisesRegex(issuer.IssueFault,'reviewed scope'):invoke(f,approved_scope_sha256='0'*64)
            self.assertFalse((f.tree.anchor/'approval').exists()); self.assertFalse(f.tree.events)

    def test_valid_hash_of_out_of_scope_policy_is_not_enough(self):
        import json
        with fixture() as f:
            changed=json.loads(f.scope); changed['attempts']=2
            raw=issuer.encoded(changed)
            with self.assertRaisesRegex(issuer.IssueFault,'single reviewed'):invoke(f,scope_bytes=raw,approved_scope_sha256=hashlib.sha256(raw).hexdigest())
            self.assertFalse((f.tree.anchor/'approval').exists())

    def test_grant_changes_fail_before_publication(self):
        for offset in (0,16,48,80,112,144,176,180,184,208,216,224):
            with self.subTest(offset=offset),fixture() as f:
                changed=bytearray(f.grant);changed[offset]^=1
                with self.assertRaises(issuer.IssueFault):invoke(f,grant=bytes(changed))
                self.assertFalse((f.tree.anchor/'approval').exists())

    def test_expired_and_changed_lifetimes_block_publication(self):
        for case in ('expired','child','boot'):
            with self.subTest(case=case),fixture() as f:
                if case=='expired':
                    with patch.object(issuer.time,'clock_gettime_ns',return_value=1_000_000_000):
                        with self.assertRaisesRegex(issuer.IssueFault,'expired'):invoke(f)
                else:
                    if case=='child':f.child.side_effect=[f.candidate,dict(f.candidate,child=(333,222,1112))]
                    else:f.boot.side_effect=[b'b'*32,b'c'*32]
                    with self.assertRaisesRegex(issuer.IssueFault,'expired or candidate'):invoke(f)
                self.assertFalse((f.tree.anchor/'approval').exists())

    def test_active_units_or_remaining_holder_block_publication(self):
        for which in ('units','census'):
            with self.subTest(which=which),fixture() as f:
                getattr(f,which).side_effect=issuer.IssueFault('not quiet')
                with self.assertRaisesRegex(issuer.IssueFault,'not quiet'):invoke(f)
                self.assertFalse((f.tree.anchor/'approval').exists())

    def test_change_after_publication_is_reported_and_not_repaired(self):
        with fixture() as f:
            f.units.side_effect=[b'paused',b'paused',b'changed']
            with self.assertRaisesRegex(issuer.IssueFault,'after publication'):invoke(f)
            self.assertEqual((f.tree.anchor/'approval').read_bytes(),f.grant)
            f.units.side_effect=None;f.units.return_value=b'paused'
            with self.assertRaises(FileExistsError):invoke(f)

    def test_bad_stamp_reservation_or_registry_rejected(self):
        for leaf in ('registry.id','registry/parent.once'):
            with self.subTest(leaf=leaf),fixture() as f:
                path=f.tree.anchor/leaf;path.chmod(0o600);path.write_bytes(b'bad')
                with self.assertRaises(issuer.IssueFault):invoke(f)
                self.assertFalse((f.tree.anchor/'approval').exists())

    def test_untrusted_ancestor_and_nonroot_caller_do_not_publish(self):
        for case in ('mode','uid'):
            with self.subTest(case=case),fixture() as f:
                if case=='mode':(f.tree.base/'var').chmod(0o777)
                else:f.tree.uid=1000
                with self.assertRaises(issuer.IssueFault):invoke(f)
                self.assertFalse((f.tree.anchor/'approval').exists())

    def test_policy_builder_rejects_guessed_or_boolean_identifiers(self):
        for args in ((True,1,1),(0,1,1),(128,1,1),(4,True,1),(4,1,0)):
            with self.subTest(args=args),self.assertRaises(ValueError):
                policy.make_scope(current_address=args[0],registry_dev=args[1],registry_ino=args[2])


if __name__=='__main__':unittest.main()
