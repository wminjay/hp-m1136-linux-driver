"""Local DATA-only tests; all faults/temp cleanup are fixture-owned, not recovery."""
import ast
from dataclasses import asdict
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from driver_reimplementation import print_sealed_preparation as sealed
from driver_reimplementation.print_image_snapshot import PrivateFakeSnapshot
from driver_reimplementation.print_linux_image import REVIEWED_FAKE_DATA, PRODUCTION_SHA256
FIXTURES = ROOT / 'analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence'


class SealedPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.base = Path(self.temp.name)
        os.chmod(self.base, 0o700); self.fds = []; self.objects = []; self.index = 0
        self.data = (FIXTURES / 'fake-cli').read_bytes()

    def tearDown(self):
        for obj in reversed(self.objects): obj.close()
        for fd in self.fds: os.close(fd)
        self.temp.cleanup()

    def root(self):
        self.index += 1; p = self.base / str(self.index); p.mkdir(mode=0o700); os.chmod(p, 0o700)
        fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC); self.fds.append(fd)
        return p, fd

    def obj(self, fd, name='image', attempt='a' * 64):
        s = os.fstat(fd)
        o = sealed.SealedFakePreparation(fd, expected_root=(s.st_dev, s.st_ino), attempt_id=attempt, directory_name=name)
        self.objects.append(o); return o

    def stopped(self, o, data=None):
        try: result = o.run(self.data if data is None else data)
        except sealed.PreparationFault: result = o.status()
        self.assertTrue(result.failed); self.assertFalse(result.preparation_completed)
        self.assertFalse(result.safe_to_retry); self.assertFalse(result.root_released)
        return result

    def test_five_images_complete_and_all_resources_closed(self):
        for role in REVIEWED_FAKE_DATA:
            with self.subTest(role=role):
                p, fd = self.root(); o = self.obj(fd); r = o.run((FIXTURES / role).read_bytes())
                self.assertTrue(r.preparation_completed); self.assertTrue(r.snapshot_prepare_returned)
                self.assertTrue(r.snapshot_close_returned); self.assertTrue(r.seal_close_returned)
                self.assertEqual(r.checkpoint_returns, ('seal-file', 'seal-root'))
                self.assertEqual(r.known_fds_not_close_attempted, 0)
                self.assertEqual(stat.S_IMODE((p / 'image/backend.data').stat().st_mode), 0o400)
                f = sealed.inspect_preparation_seal((p / sealed.SEAL).read_bytes())
                self.assertEqual(f.attempt_id, 'a' * 64); self.assertFalse(f.reservation_acknowledged)
                for k in ('safe_to_retry','root_released','execution_authorized','executable_fd_bound',
                          'running_image_attested','dependency_closure_verified','power_loss_durability_proven'):
                    self.assertFalse(getattr(r, k))
                self.assertIsInstance(os.fstat(fd).st_ino, int)

    def test_arguments_rejected_without_io(self):
        p, fd = self.root(); s = os.fstat(fd)
        good = dict(root_fd=fd, expected_root=(s.st_dev, s.st_ino), attempt_id='a'*64, directory_name='image')
        for key, value in [('root_fd',True),('root_fd',-1),('expected_root',[1,2]),('expected_root',(True,2)),
                           ('expected_root',(1,0)),('expected_root',(2**64,1)),('attempt_id','A'*64),
                           ('attempt_id','b'*63),('directory_name','../x'),('directory_name',sealed.SEAL),
                           ('directory_name','x'*65),('directory_name',None)]:
            with self.subTest(key=key, value=value), patch.object(os,'open',side_effect=AssertionError('IO')):
                with self.assertRaises(sealed.PreparationFault): sealed.SealedFakePreparation(**{**good,key:value})
        self.assertEqual(list(p.iterdir()), [])

    def test_root_identity_permissions_and_flags(self):
        for case in ('identity','mode','cloexec','closed'):
            p, fd = self.root(); o = self.obj(fd)
            if case=='identity': o._expected=(o._expected[0],o._expected[1]+1)
            if case=='mode': os.chmod(p,0o755)
            if case=='cloexec': os.set_inheritable(fd,True)
            if case=='closed': os.close(fd); self.fds.remove(fd)
            try: self.assertFalse(self.stopped(o).exclusive_open_returned)
            finally:
                os.chmod(p,0o700)
                if case!='closed': os.set_inheritable(fd,False)
            self.assertFalse((p/sealed.SEAL).exists())

    def test_invalid_image_consumes_root_without_snapshot(self):
        production=(FIXTURES/'production-build-only/m1136-print-usb').read_bytes()
        self.assertEqual(hashlib.sha256(production).hexdigest(),PRODUCTION_SHA256)
        for data in (production,b'unknown',bytearray(self.data),None):
            p,fd=self.root();o=self.obj(fd)
            with self.assertRaises(sealed.PreparationFault): o.run(data)
            r=o.status();self.assertTrue(r.reservation_acknowledged);self.assertTrue(r.snapshot_call_started)
            self.assertFalse(r.snapshot_prepare_returned);self.assertEqual([x.name for x in p.iterdir()],[sealed.SEAL])
            self.assertFalse(self.stopped(self.obj(fd,'other','b'*64)).snapshot_call_started)

    def test_every_existing_seal_blocks_without_adoption(self):
        for kind in ('empty','garbage','legacy','directory','symlink','fifo'):
            p,fd=self.root();leaf=p/sealed.SEAL
            if kind=='directory': leaf.mkdir(mode=0o700)
            elif kind=='symlink': leaf.symlink_to('absent')
            elif kind=='fifo': os.mkfifo(leaf,0o600)
            else: leaf.write_bytes({'empty':b'','garbage':b'bad','legacy':b'M1136PARENT\x01'}[kind]);leaf.chmod(0o600)
            before=leaf.lstat();r=self.stopped(self.obj(fd));after=leaf.lstat()
            self.assertFalse(r.snapshot_call_started);self.assertTrue(r.acquisition_unknown)
            self.assertEqual((before.st_ino,before.st_size,before.st_mode,before.st_mtime_ns),
                             (after.st_ino,after.st_size,after.st_mode,after.st_mtime_ns))

    def test_existing_snapshot_is_not_overwritten_but_seal_remains(self):
        p,fd=self.root();(p/'image').mkdir(mode=0o700);(p/'image/keep').write_bytes(b'keep')
        self.stopped(self.obj(fd));self.assertEqual((p/'image/keep').read_bytes(),b'keep')
        self.assertTrue((p/sealed.SEAL).exists())

    def test_new_ids_and_names_cannot_reuse_successful_root(self):
        p,fd=self.root();self.assertTrue(self.obj(fd).run(self.data).preparation_completed)
        before=(p/sealed.SEAL).read_bytes()
        for name,attempt in (('other','b'*64),('image','c'*64),('third','a'*64)):
            r=self.stopped(self.obj(fd,name,attempt));self.assertFalse(r.snapshot_call_started)
            self.assertEqual((p/sealed.SEAL).read_bytes(),before)
        self.assertEqual(set(x.name for x in p.iterdir()),{sealed.SEAL,'image'})
        # The old parent's exclusive open flags also reject this DIFFERENT-format marker.
        with self.assertRaises(FileExistsError):
            os.open(sealed.SEAL,os.O_WRONLY|os.O_APPEND|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)

    def test_different_roots_are_not_a_global_lock(self):
        for _ in range(2):
            p,fd=self.root();self.assertTrue(self.obj(fd).run(self.data).preparation_completed)

    def test_lost_open_return_never_guesses_descriptor(self):
        real=os.open
        for effect in (False,True):
            p,fd=self.root();o=self.obj(fd);hidden=[]
            def opening(name,*a,**kw):
                if name==sealed.SEAL:
                    if effect:hidden.append(real(name,*a,**kw))
                    raise OSError('lost open')
                return real(name,*a,**kw)
            try:
                with patch.object(os,'open',side_effect=opening):r=self.stopped(o)
                self.assertTrue(r.acquisition_unknown);self.assertFalse(r.exclusive_open_returned)
                self.assertEqual(r.known_fds_not_close_attempted,0)
                self.assertEqual((p/sealed.SEAL).exists(),effect)
            finally:
                for lost in hidden:os.close(lost)  # fixture knowledge, NOT controller recovery

    def test_short_writes_append_and_readback(self):
        p,fd=self.root();o=self.obj(fd);real=os.write;calls=[]
        def writing(n,data):
            if n==o._fd:
                calls.append(n);os.lseek(n,0,os.SEEK_SET);return real(n,data[:17])
            return real(n,data)
        with patch.object(os,'write',side_effect=writing):r=o.run(self.data)
        self.assertTrue(r.preparation_completed);self.assertGreater(len(calls),1)
        self.assertEqual((p/sealed.SEAL).read_bytes(),o._payload)

    def test_write_count_shapes_and_bound(self):
        real=os.write
        for style in (0,-1,True,None,'over','bound'):
            p,fd=self.root();o=self.obj(fd);calls=[]
            def writing(n,data):
                if n!=o._fd:return real(n,data)
                calls.append(n)
                if style=='over':return len(data)+1
                if style=='bound':return real(n,data[:1])
                return style
            with patch.object(os,'write',side_effect=writing):r=self.stopped(o)
            self.assertFalse(r.snapshot_call_started)
            self.assertEqual(len(calls),64 if style=='bound' else 1)
            self.assertEqual((p/sealed.SEAL).stat().st_size,64 if style=='bound' else 0)

    def test_write_return_loss_preserves_prefix(self):
        real=os.write
        for effect in (False,True):
            p,fd=self.root();o=self.obj(fd)
            def writing(n,data):
                if effect:real(n,data[:7])
                raise OSError('lost write')
            with patch.object(os,'write',side_effect=writing):r=self.stopped(o)
            self.assertTrue(r.write_uncertain);self.assertEqual(r.accepted_seal_bytes,0)
            self.assertEqual((p/sealed.SEAL).stat().st_size,7 if effect else 0)
            self.assertFalse(self.stopped(self.obj(fd,'different','b'*64)).snapshot_call_started)

    def test_pread_progress_shapes_and_bounds(self):
        real=os.pread
        for style in ('short','empty','wrong','nonbytes','over','bound'):
            p,fd=self.root();o=self.obj(fd);calls=[]
            def reading(n,size,offset):
                if n!=o._fd:return real(n,size,offset)
                calls.append(n)
                if style=='short':return real(n,min(size,13),offset)
                if style=='empty':return b''
                if style=='wrong':return b'X'*size
                if style=='nonbytes':return None
                if style=='over':return b'X'*(size+1)
                return real(n,1,offset)
            with patch.object(os,'pread',side_effect=reading):
                if style=='short':self.assertTrue(o.run(self.data).preparation_completed)
                else:self.assertFalse(self.stopped(o).snapshot_call_started)
            if style=='bound':self.assertEqual(len(calls),64)

    def test_both_reservation_sync_boundaries_before_and_after_effect(self):
        real=os.fsync
        for point in (1,2):
            for effect in (False,True):
                p,fd=self.root();o=self.obj(fd);calls=[]
                def sync(n):
                    calls.append(n)
                    if len(calls)==point:
                        if effect:real(n)
                        raise OSError('sync receipt loss')
                    real(n)
                with patch.object(os,'fsync',side_effect=sync):r=self.stopped(o)
                self.assertEqual(len(calls),point);self.assertFalse(r.snapshot_call_started)
                self.assertEqual(r.pending_checkpoint,('seal-file','seal-root')[point-1])
                self.assertEqual(len(r.checkpoint_returns),point-1)
                facts=sealed.inspect_preparation_seal((p/sealed.SEAL).read_bytes())
                self.assertFalse(facts.reservation_acknowledged);self.assertFalse(facts.snapshot_observed)

    def test_seal_mutation_at_sync_stops_before_snapshot(self):
        real=os.fsync
        for kind in ('bytes','mode','link','replace','root-mode'):
            p,fd=self.root();o=self.obj(fd);done=[]
            def sync(n):
                real(n)
                if not done:
                    done.append(True);leaf=p/sealed.SEAL
                    if kind=='bytes':leaf.write_bytes(b'X'*len(o._payload))
                    elif kind=='mode':leaf.chmod(0o400)
                    elif kind=='link':os.link(leaf,p/'alias')
                    elif kind=='replace':leaf.rename(p/'old');leaf.write_bytes(o._payload);leaf.chmod(0o600)
                    else:p.chmod(0o755)
            try:
                with patch.object(os,'fsync',side_effect=sync):self.assertFalse(self.stopped(o).snapshot_call_started)
            finally:p.chmod(0o700)

    def test_snapshot_checkpoint_failure_cleans_without_releasing_root(self):
        p,fd=self.root();o=self.obj(fd);real=os.fsync;calls=[]
        def sync(n):
            calls.append(n)
            if len(calls)==3:raise OSError('snapshot startup sync')
            real(n)
        with patch.object(os,'fsync',side_effect=sync):r=self.stopped(o)
        self.assertTrue(r.reservation_acknowledged);self.assertTrue(r.snapshot_call_started)
        self.assertFalse(r.snapshot_prepare_returned);self.assertEqual(r.known_fds_not_close_attempted,0)
        self.assertFalse(self.stopped(self.obj(fd,'new','b'*64)).snapshot_call_started)

    def test_lost_prepare_return_still_closes_known_child(self):
        p,fd=self.root();o=self.obj(fd);real=PrivateFakeSnapshot.prepare
        def prepare(child,data):real(child,data);raise OSError('lost preparation return')
        with patch.object(PrivateFakeSnapshot,'prepare',prepare):r=self.stopped(o)
        self.assertFalse(r.snapshot_prepare_returned);self.assertTrue(r.snapshot.readback_observed)
        self.assertTrue(r.snapshot_close_returned);self.assertEqual(r.known_fds_not_close_attempted,0)

    def test_lost_child_close_before_or_after_effect_no_retry(self):
        real=PrivateFakeSnapshot.close
        for effect in (False,True):
            p,fd=self.root();o=self.obj(fd);calls=[]
            def closing(child):
                calls.append(child)
                if effect:real(child)
                raise OSError('lost composite close')
            try:
                with patch.object(PrivateFakeSnapshot,'close',closing):
                    r=self.stopped(o);o.close();self.assertEqual(len(calls),1)
                self.assertTrue(r.snapshot_close_unknown);self.assertTrue(r.seal_close_returned)
                self.assertEqual(r.known_fds_not_close_attempted,0 if effect else 3)
            finally:real(o._child)  # separate fixture cleanup never clears wrapper uncertainty
            self.assertTrue(o.status().snapshot_close_unknown)

    def test_seal_close_unknown_and_reused_fd_canary(self):
        real=os.close
        for effect in (False,True):
            p,fd=self.root();o=self.obj(fd);canary=[];calls=[]
            def closing(n):
                if n==o._fd:
                    calls.append(n)
                    if effect:
                        real(n);canary.append(os.open(p/'canary',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC,0o600))
                    raise OSError('lost seal close')
                real(n)
            try:
                with patch.object(os,'close',side_effect=closing):
                    r=o.run(self.data);self.assertTrue(r.failed);o.close();self.assertEqual(len(calls),1)
                self.assertTrue(r.close_uncertain);self.assertFalse(r.preparation_completed)
                self.assertEqual(r.known_fds_not_close_attempted,0)
                if effect:self.assertEqual(canary,[o._fd]);os.fstat(canary[0])
            finally:
                real(canary[0] if effect else o._fd)  # known only to injection fixture

    def test_interrupt_during_child_close_still_closes_seal(self):
        p,fd=self.root();o=self.obj(fd);real=PrivateFakeSnapshot.close
        def closing(child):real(child);raise KeyboardInterrupt()
        with patch.object(PrivateFakeSnapshot,'close',closing):
            with self.assertRaises(KeyboardInterrupt):o.run(self.data)
        self.assertTrue(o.status().seal_close_returned);self.assertTrue(o.status().snapshot_close_unknown)

    def test_reentry_does_not_close_under_active_owner(self):
        for boundary in ('open','write','fsync','prepare','close'):
            p,fd=self.root();o=self.obj(fd);entered=[]
            target=PrivateFakeSnapshot if boundary=='prepare' else os
            real=getattr(target,boundary)
            def callback(*a,**kw):
                if not entered:
                    entered.append(True)
                    with self.assertRaises(sealed.PreparationFault):o.close()
                    if o._fd is not None:os.fstat(o._fd)
                return real(*a,**kw)
            with patch.object(target,boundary,callback):r=self.stopped(o)
            self.assertTrue(entered);self.assertEqual(r.known_fds_not_close_attempted,0)

    def test_foreign_control_poisons_but_owner_cleans(self):
        p,fd=self.root();o=self.obj(fd);real=os.write;errors=[]
        def foreign():
            try:o.close()
            except sealed.PreparationFault:errors.append(True)
        def writing(n,data):
            t=threading.Thread(target=foreign);t.start();t.join();os.fstat(n)
            return real(n,data)
        with patch.object(os,'write',side_effect=writing):r=self.stopped(o)
        self.assertEqual(errors,[True]);self.assertEqual(r.known_fds_not_close_attempted,0)

    def test_pending_status_and_order_before_snapshot(self):
        p,fd=self.root();o=self.obj(fd);real=os.fsync;seen=[];prepare=PrivateFakeSnapshot.prepare
        def sync(n):
            r=o.status()
            if len(seen)<2:
                self.assertFalse(r.snapshot_call_started);self.assertIsNotNone(r.pending_checkpoint)
            seen.append(r);real(n)
        def preparing(child,data):
            r=o.status();self.assertTrue(r.reservation_acknowledged)
            self.assertEqual(r.checkpoint_returns,('seal-file','seal-root'))
            self.assertTrue((p/sealed.SEAL).exists());return prepare(child,data)
        with patch.object(os,'fsync',side_effect=sync),patch.object(PrivateFakeSnapshot,'prepare',preparing):
            self.assertTrue(o.run(self.data).preparation_completed)
        self.assertEqual(len(seen),7)

    def test_close_before_run_and_second_run_are_stopped(self):
        for before in (False,True):
            p,fd=self.root();o=self.obj(fd)
            if before:o.close()
            else:o.run(self.data)
            with patch.object(os,'open',side_effect=AssertionError('reopen')):
                with self.assertRaises(sealed.PreparationFault):o.run(self.data)
                o.close()
            self.assertEqual((p/sealed.SEAL).exists(),not before)

    def test_anchor_rename_is_not_path_authentication(self):
        p,fd=self.root();o=self.obj(fd);new=p.with_name('renamed');p.rename(new)
        self.assertTrue(o.run(self.data).preparation_completed);self.assertTrue((new/sealed.SEAL).exists())

    def test_two_python_processes_different_ids_and_names_one_preparation(self):
        p,fd=self.root();gate,writer=os.pipe();children=[]
        code='''import os,sys,json,resource
resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.umask(0o077)
sys.path.insert(0,sys.argv[1])
from driver_reimplementation.print_sealed_preparation import SealedFakePreparation,PreparationFault
root=int(sys.argv[2]);gate=int(sys.argv[3]);os.set_inheritable(root,False);os.set_inheritable(gate,False)
s=os.fstat(root);o=SealedFakePreparation(root,expected_root=(s.st_dev,s.st_ino),attempt_id=sys.argv[4]*64,directory_name=sys.argv[4])
data=open(sys.argv[5],'rb').read();os.read(gate,1);os.close(gate)
try:o.run(data)
except PreparationFault:pass
r=o.close();os.close(root)
print(json.dumps(dict(completed=r.preparation_completed,started=r.snapshot_call_started,failed=r.failed)))
'''
        try:
            for label in ('a','b'):
                children.append(subprocess.Popen([sys.executable,'-I','-B','-c',code,str(ROOT),str(fd),str(gate),label,str(FIXTURES/'fake-cli')],
                    pass_fds=(fd,gate),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','TMPDIR':str(self.base)}))
            os.close(gate);gate=None;os.write(writer,b'xx');os.close(writer);writer=None
            results=[]
            for child in children:
                out,err=child.communicate();self.assertEqual(child.returncode,0);self.assertEqual(err,b'');results.append(json.loads(out))
            self.assertEqual(sum(x['completed'] for x in results),1);self.assertEqual(sum(x['started'] for x in results),1)
            self.assertEqual(len(list(p.iterdir())),2)
        finally:
            if gate is not None:os.close(gate)
            if writer is not None:os.close(writer)
            for child in children:
                if child.returncode is None:child.wait()

    def test_intent_parser_all_prefixes_mutations_and_types(self):
        p,fd=self.root();o=self.obj(fd);data=o._payload
        for n in range(len(data)):
            with self.assertRaises(sealed.PreparationFault):sealed.inspect_preparation_seal(data[:n])
        for n in range(len(data)):
            bad=bytearray(data);bad[n]^=1
            with self.assertRaises(sealed.PreparationFault):sealed.inspect_preparation_seal(bytes(bad))
        for bad in (None,bytearray(data),memoryview(data),data+b'x',b'x'*1025):
            with self.assertRaises(sealed.PreparationFault):sealed.inspect_preparation_seal(bad)
        f=sealed.inspect_preparation_seal(data);self.assertFalse(f.safe_to_retry)
        with self.assertRaises(AttributeError):f.attempt_id='b'*64

    def test_intent_parser_recomputed_checksums_canonical_schema(self):
        p,fd=self.root();o=self.obj(fd);record=json.loads(o._payload[len(sealed.MAGIC)+4:-32])
        payloads=[json.dumps(record).encode(),b'{"x":1,"x":1}',b'['*400+b']'*400]
        for key,value in [('root',[True,2]),('root',[1,0]),('scope','execute'),('format','other'),('directory','../x'),('attempt_id','A'*64)]:
            payloads.append(json.dumps({**record,key:value},sort_keys=True,separators=(',',':')).encode())
        for payload in payloads:
            prefix=sealed.MAGIC+struct.pack('>I',len(payload))+payload
            with self.assertRaises(sealed.PreparationFault):sealed.inspect_preparation_seal(prefix+hashlib.sha256(prefix).digest())
        with patch.object(os,'open',side_effect=AssertionError('IO')),patch.object(os,'fstat',side_effect=AssertionError('IO')):
            self.assertEqual(sealed.inspect_preparation_seal(o._payload).directory,'image')

    def test_pending_open_and_seal_close_are_uncertain_until_return(self):
        p,fd=self.root();o=self.obj(fd);opening=os.open;closing=os.close;seen=[]
        def open_call(name,*a,**kw):
            if name==sealed.SEAL:
                self.assertTrue(o.status().acquisition_unknown);self.assertFalse(o.status().exclusive_open_returned)
                seen.append('open')
            return opening(name,*a,**kw)
        def close_call(n):
            if n==o._fd:
                r=o.status();self.assertTrue(r.close_uncertain);self.assertFalse(r.seal_close_returned)
                self.assertEqual(r.known_fds_not_close_attempted,0);seen.append('close')
            return closing(n)
        with patch.object(os,'open',open_call),patch.object(os,'close',close_call):r=o.run(self.data)
        self.assertEqual(seen,['open','close']);self.assertFalse(r.acquisition_unknown);self.assertFalse(r.close_uncertain)

    def test_malformed_or_premature_child_close_return_stays_unknown(self):
        real=PrivateFakeSnapshot.close
        for style in ('none','held','closed-none'):
            p,fd=self.root();o=self.obj(fd);calls=[]
            def closing(child):
                calls.append(child)
                if style=='closed-none':real(child)
                return child.status() if style=='held' else None
            try:
                with patch.object(PrivateFakeSnapshot,'close',closing):
                    r=self.stopped(o);o.close();self.assertEqual(len(calls),1)
                self.assertTrue(r.snapshot_close_unknown);self.assertFalse(r.snapshot_close_returned)
                self.assertTrue(r.seal_close_returned)
            finally:real(o._child)  # independent fixture cleanup, not permission to retry
            self.assertTrue(o.status().snapshot_close_unknown)

    def test_seal_changes_after_child_prepare_are_detected_and_child_closed(self):
        p,fd=self.root();o=self.obj(fd);real=PrivateFakeSnapshot.prepare
        def prepare(child,data):
            result=real(child,data);(p/sealed.SEAL).write_bytes(b'X'*len(o._payload));return result
        with patch.object(PrivateFakeSnapshot,'prepare',prepare):r=self.stopped(o)
        self.assertTrue(r.snapshot_prepare_returned);self.assertTrue(r.snapshot_close_returned)
        self.assertEqual(r.known_fds_not_close_attempted,0);self.assertFalse(r.preparation_completed)
        self.assertEqual((p/'image/backend.data').read_bytes(),self.data)

    def test_no_launch_repair_or_transfer_api_or_assert_guards(self):
        source=(ROOT/'driver_reimplementation/print_sealed_preparation.py').read_text();tree=ast.parse(source,feature_version=(3,11))
        self.assertFalse(any(isinstance(n,ast.Assert) for n in ast.walk(tree)))
        forbidden={'unlink','rmdir','remove','rename','replace','truncate','ftruncate','chmod','fchmod','execve','fexecve','fork','spawn','Popen','system','socket'}
        calls={n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)}
        self.assertFalse(calls & forbidden)
        for name in ('fileno','__del__','__enter__','__exit__','resume','retry','unlock','launch','handoff'):
            self.assertFalse(hasattr(sealed.SealedFakePreparation,name))
        self.assertIs(type(self).fail,unittest.TestCase.fail)


if __name__=='__main__':unittest.main()
