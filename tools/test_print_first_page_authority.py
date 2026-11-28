"""Grant byte validation and actual child refusal tests, without USB symbols."""
import ctypes
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import unittest

from driver_reimplementation import print_first_page_authority as wire
from driver_reimplementation import print_first_page_prelaunch as page
from tools.test_print_first_page_inputs import ROOT, NATIVE, BUNDLE

Digest = ctypes.c_ubyte * 32


class Expected(ctypes.Structure):
    _fields_ = [(name, Digest) for name in ('plan', 'build', 'session', 'scope', 'boot')] + [
        ('parent_pid', ctypes.c_uint32), ('uid', ctypes.c_uint32)] + [
        (name, ctypes.c_uint64) for name in ('parent_start', 'now_ns', 'registry_dev', 'registry_ino')]


class Authority(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(); cls.addClassCleanup(temp.cleanup)
        cls.work = Path(temp.name)
        cls.flags = ['-std=c11', '-D_POSIX_C_SOURCE=200809L', '-O1', '-Wall', '-Wextra', '-Werror', '-I', str(NATIVE)]
        lib = cls.work / ('authority.dylib' if sys.platform == 'darwin' else 'authority.so')
        shared = ['-dynamiclib'] if sys.platform == 'darwin' else ['-shared', '-fPIC']
        subprocess.run(['/usr/bin/cc', *cls.flags, *shared, str(NATIVE/'print_first_page_authority.c'), '-o', lib], check=True)
        cls.lib = ctypes.CDLL(str(lib))
        cls.lib.pfa_match_grant.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(Expected)]
        cls.lib.pfa_match_grant.restype = ctypes.c_int
        cls.lib.pfa_parse_parent_stat.argtypes = [ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint,ctypes.POINTER(ctypes.c_uint64)]
        cls.lib.pfa_parse_parent_stat.restype = ctypes.c_int
        cls.exe = cls.work / 'refuse-only'
        sources = ('print_first_page_main.c', 'print_first_page_admission.c', 'print_first_page_authority.c',
                   'print_first_page_transaction.c', 'print_first_page_handoff.c', 'print_first_page_inputs.c', 'print_usb_journal.c')
        subprocess.run(['/usr/bin/cc', *cls.flags, *(str(NATIVE/n) for n in sources),
                        str(ROOT/'tools/test_print_first_page_never_send.c'), '-o', cls.exe], check=True)
        cls.manifest = (BUNDLE/'manifest.json').read_bytes(); cls.job = (BUNDLE/'offline-only.job').read_bytes()

    def grant(self):
        return wire.Grant(*(hashlib.sha256(n.encode()).digest() for n in ('plan', 'build', 'session', 'scope', 'boot')),
                          1234, 1000, 5678, 10_000, 50_000, 45826, 131774)

    def expected(self, grant, now=20_000):
        e = Expected()
        for name in ('plan', 'build', 'session', 'scope', 'boot'):
            setattr(e, name, Digest.from_buffer_copy(getattr(grant, name)))
        for name in ('parent_pid', 'uid', 'parent_start', 'registry_dev', 'registry_ino'):
            setattr(e, name, getattr(grant, name))
        e.now_ns = now
        return e

    def check(self, data, expected):
        return self.lib.pfa_match_grant(ctypes.create_string_buffer(data), len(data), ctypes.byref(expected))

    def test_grant_python_c_round_trip(self):
        g = self.grant(); data = g.encode()
        self.assertEqual((len(data), wire.parse_grant(data), self.check(data, self.expected(g))), (256, g, 0))

    def test_every_grant_byte_is_bound(self):
        g = self.grant(); data = g.encode(); e = self.expected(g)
        # Time fields are tested separately: altering an in-range validity
        # interval can still describe a valid grant, rather than corrupt data.
        for offset in (*range(192), *range(208, 256)):
            bad = bytearray(data); bad[offset] ^= 1
            with self.subTest(offset=offset):
                self.assertNotEqual(self.check(bytes(bad), e), 0)

    def test_half_open_time_interval_and_max_window(self):
        g = self.grant()
        for now, accepted in ((9999, False), (10000, True), (49999, True), (50000, False)):
            self.assertEqual(self.check(g.encode(), self.expected(g, now)) == 0, accepted)
        for begin, end in ((0, 100), (100, 100), (100, 99), (1, wire.MAX_WINDOW_NS+2)):
            bad = bytearray(g.encode()); struct.pack_into('>QQ', bad, 192, begin, end)
            self.assertNotEqual(self.check(bytes(bad), self.expected(g)), 0)
            with self.assertRaises(wire.AuthorityFault):
                wire.parse_grant(bytes(bad))

    def test_zero_and_changed_expected_facts_cannot_match(self):
        g = self.grant()
        for name, _ in Expected._fields_:
            e = self.expected(g)
            if name in ('plan', 'build', 'session', 'scope', 'boot'):
                setattr(e, name, Digest())
            elif name == 'now_ns':
                e.now_ns = 50000
            else:
                setattr(e, name, getattr(e, name)+1)
            with self.subTest(name=name):
                self.assertNotEqual(self.check(g.encode(), e), 0)

    def test_invalid_grant_size_and_padding(self):
        data = self.grant().encode()
        for bad in (data[:-1], data+b'x', data[:224]+b'\x01'+data[225:]):
            with self.subTest(size=len(bad)), self.assertRaises(wire.AuthorityFault):
                wire.parse_grant(bad)
            self.assertNotEqual(self.check(bad, self.expected(self.grant())), 0)

    def parent_stat(self,raw,*,pid=3385):
        start=ctypes.c_uint64(0x1234)
        rc=self.lib.pfa_parse_parent_stat(ctypes.create_string_buffer(raw),len(raw),pid,ctypes.byref(start))
        if rc:self.assertEqual(start.value,0x1234,'failed parse must not publish a partial start time')
        return rc,start.value

    def test_actual_pi_disk_wait_sample_and_living_states(self):
        raw=(ROOT/'tools/fixtures/print-parent-d.stat').read_bytes()
        for state in (b'R',b'S',b'D'):
            with self.subTest(state=state):
                self.assertEqual(self.parent_stat(raw.replace(b') D ',b') '+state+b' ')),(0,22720552))

    def test_stopped_traced_dead_and_unknown_states_still_fail(self):
        raw=(ROOT/'tools/fixtures/print-parent-d.stat').read_bytes()
        for state in (b'T',b't',b'Z',b'X',b'x',b'I',b'?',b'\x00'):
            with self.subTest(state=state):self.assertNotEqual(self.parent_stat(raw.replace(b') D ',b') '+state+b' '))[0],0)

    def test_parent_stat_framing_counts_thread_identity_and_integer_bounds(self):
        raw=(ROOT/'tools/fixtures/print-parent-d.stat').read_bytes();head,tail=raw.rsplit(b') ',1);parts=tail[:-1].split(b' ')
        cases=[raw[:-1],raw+b'x',raw+b'\n',raw.replace(b'python3.11',b'python\n3.11'),raw.replace(b'python3.11',b'python\x003.11')]
        for index,value in ((17,b'2'),(17,b'01'),(19,b'0'),(19,b'-1'),(19,b'18446744073709551616'),(3,b'+1'),(3,b'x')):
            changed=parts.copy();changed[index]=value;cases.append(head+b') '+b' '.join(changed)+b'\n')
        cases.extend((head+b') '+b' '.join(parts[:-1])+b'\n',head+b') '+b' '.join(parts+[b'0'])+b'\n',
                      head+b') '+b' '.join(parts)+b' \n'))
        for case in cases:
            with self.subTest(case=case):self.assertNotEqual(self.parent_stat(case)[0],0)
        for pid in (0,3384,2**31):
            with self.subTest(pid=pid):self.assertNotEqual(self.parent_stat(raw,pid=pid)[0],0)

    def test_parent_stat_all_truncated_prefixes_fail_without_partial_output(self):
        raw=(ROOT/'tools/fixtures/print-parent-d.stat').read_bytes()
        for length in range(len(raw)):
            with self.subTest(length=length):self.assertNotEqual(self.parent_stat(raw[:length])[0],0)

    def test_parent_stat_standalone_memory_bounds(self):
        raw=(ROOT/'tools/fixtures/print-parent-d.stat').read_bytes()
        for sanitized in (False,True):
            with self.subTest(sanitized=sanitized):
                exe=self.work/('parent-stat-sanitized' if sanitized else 'parent-stat-normal')
                flags=['-fsanitize=address,undefined','-fno-sanitize-recover=all','-fno-omit-frame-pointer'] if sanitized else []
                subprocess.run(['/usr/bin/cc',*self.flags,*flags,str(NATIVE/'print_first_page_authority.c'),
                    str(ROOT/'tools/test_print_parent_stat.c'),'-o',str(exe)],check=True,stdin=subprocess.DEVNULL)
                result=subprocess.run((str(exe),),input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0:abort_on_error=1','UBSAN_OPTIONS':'halt_on_error=1'})
                self.assertEqual((result.returncode,result.stderr),(0,b''))
                self.assertRegex(result.stdout,rb'^\d+ parent-stat checks; parser only, no process or device\n$')

    def exercise(self, decision, *, corrupt_job=False, stop=False):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        base = Path(temp); registry = base/'registry'; bundle = base/'bundle'
        registry.mkdir(mode=0o700); bundle.mkdir(mode=0o700)
        root = os.open(registry, os.O_RDONLY|os.O_DIRECTORY); self.addCleanup(os.close, root)
        source = os.open(bundle, os.O_RDONLY|os.O_DIRECTORY); self.addCleanup(os.close, source)
        fixed = page.VerifiedJob(self.manifest, self.job, page.MANIFEST, page.JOB, 2807)
        p = page._bind(fixed, root, page.NativeTarget(1, 23, (1,3), '000000000QHDAGR6PR1a', 100, 1000),
                       hashlib.sha256(b'NOT APPROVAL: local gate refusal').digest())
        (registry/'parent.once').write_bytes(p.record); (registry/'parent.once').chmod(0o600)
        for name, data in (('plan.bin',p.capsule), ('manifest.json',self.manifest),
                           ('offline-only.job', bytes(len(self.job)) if corrupt_job else self.job)):
            leaf = bundle/name; leaf.write_bytes(data); leaf.chmod(0o400)
        r, w = os.pipe(); command, decide = os.pipe()
        session = hashlib.sha256(b'local IPC session, no authority').digest()
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            child = subprocess.Popen([self.exe,'--first-page-supervised',str(root),str(source),str(w),str(command),session.hex()],
                                     pass_fds=(root,source,w,command), stdin=subprocess.DEVNULL, stdout=out, stderr=err)
            os.close(w); os.close(command)
            try:
                pieces = []
                for _ in range(193):
                    block = os.read(r, 193-sum(map(len,pieces)))
                    if not block: break
                    pieces.append(block)
                ready = b''.join(pieces)
                if corrupt_job:
                    self.assertEqual(ready,b'')
                else:
                    s = os.fstat(root)
                    expected = wire.ready_packet(child_pid=child.pid,parent_pid=os.getpid(),registry_dev=s.st_dev,
                                                 registry_ino=s.st_ino,capsule=p.capsule,session=session)
                    self.assertEqual(ready,expected)
                    if stop: child.send_signal(signal.SIGTERM)
                    elif decision is not None:
                        packet = decision(ready)
                        self.assertEqual(os.write(decide,packet),len(packet))
            finally:
                os.close(r); os.close(decide)
                rc = child.wait()
            out.seek(0); report = json.loads(out.read()); err.seek(0)
            self.assertEqual(err.read(),b'')
        self.assertEqual((rc,report['stage'],report['transport_called'],report['journal_created']),
                         (2,'handoff' if corrupt_job else 'admission',False,0))
        self.assertFalse(report['safe_to_retry']); self.assertFalse(report['device_print_verified'])
        self.assertEqual(sorted(n.name for n in registry.iterdir()), ['parent.once'])

    def request(self, ready):
        return wire.admission_request(ready,grant_sha256=b'g'*32,scope_sha256=b's'*32)

    def test_eof_denies_before_journal_or_transport(self): self.exercise(None)
    def test_full_packet_without_independent_authority_is_denied(self): self.exercise(self.request)
    def test_partial_packet_is_denied(self): self.exercise(lambda r:self.request(r)[:47])
    def test_trailing_packet_byte_is_denied(self): self.exercise(lambda r:self.request(r)+b'x')
    def test_zero_grant_digest_is_denied(self): self.exercise(lambda r:self.request(r)[:112]+bytes(32)+self.request(r)[144:])
    def test_wrong_session_is_denied(self): self.exercise(lambda r:self.request(r)[:80]+b'x'*32+self.request(r)[112:])
    def test_wrong_child_pid_is_denied(self): self.exercise(lambda r:self.request(r)[:24]+bytes(4)+self.request(r)[28:])
    def test_wrong_plan_is_denied(self): self.exercise(lambda r:self.request(r)[:48]+b'x'*32+self.request(r)[80:])
    def test_reserved_bytes_are_denied(self): self.exercise(lambda r:self.request(r)[:-1]+b'x')
    def test_ready_packet_is_not_a_decision(self): self.exercise(lambda r:r)
    def test_wrong_fixed_job_never_reaches_ready(self): self.exercise(None,corrupt_job=True)
    def test_signal_during_checkpoint_denies(self): self.exercise(None,stop=True)


if __name__ == '__main__':
    unittest.main()
