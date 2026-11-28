# SPDX-License-Identifier: GPL-2.0-or-later
"""OFFLINE parent controller for four pinned, previously audited FAKE binaries.

No real backend selection, Pi, services, permission grants, unlocking, retry or
recovery. A permanent parent.once seal blocks ALL plan IDs in the bound root,
even after successful fake completion. No deletion/repair/unfreeze API exists.

macOS Python has no fd-exec here. We execute an owned, 0500 private snapshot of
verified bytes, retain its fd and check identity/bytes before and after launch.
This is NOT running-image attestation or an OS sandbox against hostile same-UID/
root, namespace/ACL/mount changes, dynamic library injection or bad storage.

Use a dedicated controlling process/thread with core dumps disabled. No timeout,
kill, terminate, forced pipe closure or wait retry is used. If spawn/wait raises,
a child may exist/run; the seal remains and no cleanup/safe restoration is inferred.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import stat
import struct
import subprocess
import threading

from .print_transaction import TransactionFault, VerifiedJob, _require, _integer, _digest, _json, _identity
from .print_native_plan import parse_plan, PLAN_SIZE, MAX_JOURNAL
from .print_parent_receipts import (PARENT_MAGIC, MAX_PARENT, MAX_FRAME, MAX_FRAMES,
                                    verify_fake_success)

# These exact Mach-O bytes were statically audited in the pinned 7ff187... run.
# Caller-supplied pins alone CANNOT add an executable. Production ELF not listed.
AUDITED_FAKE_BUILDS = {
    '3c520a98736ca91bdf8e92b33d29686970f5819a380ebd2d6cc4e7ee4d7ce1df': False,
    'a4d2e08c7996e2a424c232195a35676efed6026cf1bbea21affebce054d1c8c2': True,
    '31cf3a117444b0c0db912d3d9202081fd5c7178ce1b768361b295e6aab3a7823': False,
    '065732442ddf3c5cb77c1e21de70b21832fd5db980da6a51c8f736bfe2eb6025': True,
}
POLICY_SCHEMA = 'm1136-offline-parent-policy-v1'
SEAL = 'parent.once'
ARTIFACTS = 'parent-artifacts'
MAX_BUILD = 16*1024*1024
MAX_OUTPUT = 64*1024  # Bounded readback, NOT an OS file-write quota/sandbox.


def _hash(data): return hashlib.sha256(data).hexdigest()

def _encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)+'\n').encode('ascii')


def _faults(value, build):
    _require(type(value) is dict and (not value or AUDITED_FAKE_BUILDS[build]), 'Fault settings require pinned fault build')
    bounds = {'FSYNC_AT':(1,2000), 'WRITE_AT':(1,100000), 'CLOSE_AT':(1,2),
              'NATIVE_RC':(-99,0), 'NATIVE_COUNT':(-2,65537), 'RELEASE_RC':(-99,0)}
    for key, item in value.items():
        if key == 'WRITE_STYLE':
            _require(type(item) is str and item in ('error','partial-error','zero','over','one','short'), 'Known test write style required')
        else:
            _require(key in bounds, 'Unknown test environment setting')
            _integer(item, *bounds[key])


def parse_policy(data, expected_sha256):
    _digest(expected_sha256)
    _require(type(data) is bytes and 0 < len(data) <= MAX_FRAME and _hash(data) == expected_sha256,
             'External parent policy pin/bound mismatch')
    p = _json(data, MAX_FRAME)
    _require(type(p) is dict and set(p) == {'schema','execution_kind','registry_path','registry_dev','registry_ino',
                                          'plan_sha256','build_sha256','faults'}, 'Unknown parent policy shape')
    _require(p['schema'] == POLICY_SCHEMA and p['execution_kind'] == 'audited-fake-only', 'No production policy supported')
    _require(type(p['registry_path']) is str and 0 < len(p['registry_path']) <= 1024 and
             Path(p['registry_path']).is_absolute(), 'Bounded absolute registry path required')
    _integer(p['registry_dev'], 0, 2**64-1); _integer(p['registry_ino'], 1, 2**64-1)
    _digest(p['plan_sha256']); _digest(p['build_sha256'])
    _require(p['build_sha256'] in AUDITED_FAKE_BUILDS, 'Executable is not a reviewed fake build')
    _faults(p['faults'], p['build_sha256'])
    _require(_encoded(p) == data, 'Canonical policy bytes required')
    return p


def make_policy(registry, *, plan_sha256, build_sha256, faults=None):
    """Offline bytes only; creates NO authorization, files, process or device action."""
    path = Path(registry)
    _require(not path.is_symlink(), 'Symlink registry refused')
    path = path.resolve(strict=True)
    info = path.stat()
    _require(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700 and
             info.st_uid == os.geteuid() and info.st_nlink > 0, 'Owned private registry required')
    data = _encoded(dict(schema=POLICY_SCHEMA, execution_kind='audited-fake-only', registry_path=str(path),
                         registry_dev=info.st_dev, registry_ino=info.st_ino,
                         plan_sha256=plan_sha256, build_sha256=build_sha256, faults={} if faults is None else faults))
    parse_policy(data, _hash(data))
    return data


@dataclass
class _FD:
    number: int | None = None
    close_attempted: bool = False


class _Ledger:
    """Internal append-only seal. Failed checkpoints permanently stop appends."""
    def __init__(self, owner, descriptor):
        self.owner, self.descriptor = owner, descriptor
        self.sequence, self.size = 0, 0
        self.chain = hashlib.sha256(PARENT_MAGIC).digest()
        self.failed = False
        self.identity = None
        self.pending_kind = None

    def _metadata(self, size, unchanged):
        self.owner._root_ok()
        a = os.fstat(self.descriptor.number)
        b = os.stat(SEAL, dir_fd=self.owner._root.number, follow_symlinks=False)
        self.owner._file_info(a, {0o600})
        _require(_identity(a) == _identity(b) and a.st_size == size, 'Parent seal namespace/size changed')
        if self.identity is not None:
            _require(a.st_dev == self.identity[0] and a.st_ino == self.identity[1], 'Parent seal replaced')
            if unchanged: _require(_identity(a) == self.identity, 'Parent seal metadata changed')
        self.identity = _identity(a)

    def _checkpoint(self):
        os.fsync(self.descriptor.number)
        os.fsync(self.owner._root.number)

    def append(self, kind, data):
        _require(not self.failed, 'Parent journal permanently failed')
        self.pending_kind = kind
        try:
            self._metadata(self.size, self.identity is not None)
            payload = _encoded(dict(kind=kind, execution_kind='audited-fake-only', data=data))
            _require(0 < len(payload) <= MAX_FRAME and self.sequence < MAX_FRAMES, 'Parent record bound')
            prefix = struct.pack('>II', self.sequence, len(payload))
            checksum = hashlib.sha256(self.chain+prefix+payload).digest()
            packet = (PARENT_MAGIC if self.sequence == 0 else b'')+prefix+checksum+payload
            _require(self.size+len(packet) <= MAX_PARENT, 'Parent file bound')
            self.owner._write(self.descriptor, packet, allow_failed=kind == 'end' and data.get('status') == 'unknown')
            self._checkpoint()
            self._metadata(self.size+len(packet), False)
            _require(not self.owner._failed or (kind == 'end' and data.get('status') == 'unknown'),
                     'Controller poisoned during checkpoint')
            self.chain, self.size = checksum, self.size+len(packet)
            self.sequence += 1
        except BaseException:
            self.failed = True
            raise


class OfflineController:
    """One invocation per object; root seal persists across IDs/processes/success.

    Policy and build pins are integrity inputs, not genuine user authorization.
    All sources and private snapshots are local. Caller must keep directories
    cooperative/stable and not mutate internal fields or owned descriptors.
    No destructor: known descriptors are closed once explicitly in run cleanup.
    Unknown acquisition/close is not guessed or retried; use a dedicated process.
    """
    def __init__(self, policy, *, expected_policy_sha256):
        self._policy = parse_policy(policy, expected_policy_sha256)
        self._policy_bytes = policy
        self._policy_sha = expected_policy_sha256
        self._owner = threading.current_thread()
        self._attempted = self._busy = self._failed = self._acquisition_unknown = self._close_uncertain = False
        self._descriptors = []
        self._root = self._artifacts = self._bundle = self._image = self._stdout = self._stderr = None
        self._image_identity = None
        self._ledger = None
        self._child = None
        self._pid = None
        self._stop = False
        self._spawn_attempted = self._spawn_returned = self._exit_observed = False
        self._returncode = None
        self._stage = 'new'
        self._errors = []
        self._receipt_hashes = {}

    def request_stop(self):
        # Suitable for a dedicated wrapper's signal handler: no I/O/child signal.
        self._stop = True

    def _acquire(self, function, *args, **kwargs):
        if self._stage != 'receipts': self._active()
        slot = _FD()
        self._descriptors.append(slot)
        self._acquisition_unknown = True
        slot.number = function(*args, **kwargs)
        self._acquisition_unknown = False
        return slot

    def _close(self, descriptor):
        if descriptor is None or descriptor.close_attempted or descriptor.number is None: return
        descriptor.close_attempted = True
        try: os.close(descriptor.number)
        except BaseException:
            self._close_uncertain = True
            if self._ledger is not None and (descriptor is self._ledger.descriptor or descriptor is self._root):
                self._ledger.failed = True
            raise

    def _error(self, exc):
        self._failed = True
        if len(self._errors) < 16:
            self._errors.append(dict(stage=self._stage, category='interrupted' if isinstance(exc,(KeyboardInterrupt,SystemExit)) else 'operation-error'))

    def _active(self):
        _require(not self._failed and not self._stop, 'Controller permanently stopped')

    @staticmethod
    def _file_info(info, modes):
        _require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) in modes and
                 info.st_uid == os.geteuid() and info.st_nlink == 1, 'Owned private single-link regular file required')

    @staticmethod
    def _directory_info(info):
        _require(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700 and
                 info.st_uid == os.geteuid() and info.st_nlink > 0, 'Owned 0700 directory required')

    def _directory(self, path):
        path = Path(path)
        _require(path.is_absolute() and path.resolve(strict=True) == path, 'Canonical non-symlink directory path required')
        before = path.lstat(); self._directory_info(before)
        token = self._acquire(os.open, path, os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        after = os.fstat(token.number); self._directory_info(after)
        _require((before.st_dev,before.st_ino) == (after.st_dev,after.st_ino), 'Directory changed during open')
        return token

    def _root_ok(self):
        p = self._policy
        a = os.fstat(self._root.number)
        b = os.stat(p['registry_path'], follow_symlinks=False)
        for s in (a,b):
            self._directory_info(s)
            _require((s.st_dev,s.st_ino) == (p['registry_dev'],p['registry_ino']), 'Pinned registry identity changed')

    def _read_fd(self, token, maximum, modes, *, empty=False):
        before = os.fstat(token.number); self._file_info(before, modes)
        _require((0 if empty else 1) <= before.st_size <= maximum, 'File read bound')
        os.lseek(token.number, 0, os.SEEK_SET)
        blocks, remaining = [], before.st_size+1
        while remaining:
            block = os.read(token.number, min(65536, remaining))
            if not block: break
            blocks.append(block); remaining -= len(block)
        data = b''.join(blocks)
        _require(len(data) == before.st_size and _identity(os.fstat(token.number)) == _identity(before), 'File changed during read')
        return data

    def _read_leaf(self, directory, name, maximum, modes={0o600}, *, empty=False):
        before = os.stat(name, dir_fd=directory.number, follow_symlinks=False)
        self._file_info(before, modes)
        _require((0 if empty else 1) <= before.st_size <= maximum, 'Leaf bound before open')
        token = self._acquire(os.open, name, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC, dir_fd=directory.number)
        try:
            _require(_identity(before) == _identity(os.fstat(token.number)), 'Leaf changed during open')
            data = self._read_fd(token, maximum, modes, empty=empty)
            _require(_identity(before) == _identity(os.stat(name, dir_fd=directory.number, follow_symlinks=False)), 'Leaf replaced during read')
            return data
        finally: self._close(token)

    def _write(self, token, data, *, allow_failed=False):
        offset = 0
        for _ in range(64):
            if not allow_failed: self._active()
            count = os.write(token.number, data[offset:])
            if not allow_failed: self._active()
            _require(type(count) is int and 0 < count <= len(data)-offset, 'Invalid write progress')
            offset += count
            if offset == len(data): return
        raise TransactionFault('Parent write-call bound exceeded')

    def _new_file(self, directory, name, data=None, mode=0o600):
        token = self._acquire(os.open, name, os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,
                              0o600, dir_fd=directory.number)
        self._file_info(os.fstat(token.number), {0o600})
        _require(os.fstat(token.number).st_size == 0, 'Nonempty new file')
        if data is not None:
            self._write(token, data)
            os.fchmod(token.number, mode)  # Only this newly created, owned snapshot.
        os.fsync(token.number); os.fsync(directory.number)
        return token

    def _new_directory(self, directory, name):
        self._active()
        os.mkdir(name, 0o700, dir_fd=directory.number)
        token = self._acquire(os.open, name, os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC, dir_fd=directory.number)
        self._directory_info(os.fstat(token.number))
        os.fsync(token.number); os.fsync(directory.number)
        return token

    def _image_ok(self):
        self._root_ok()
        artifact_path = Path(self._policy['registry_path'])/ARTIFACTS
        for token, path in ((self._artifacts,artifact_path),(self._bundle,artifact_path/'bundle')):
            a, b = os.fstat(token.number), path.lstat()
            self._directory_info(a); self._directory_info(b)
            _require((a.st_dev,a.st_ino) == (b.st_dev,b.st_ino), 'Snapshot directory replaced')
        path = artifact_path/'backend'
        _require(_identity(path.lstat()) == self._image_identity and
                 _identity(os.fstat(self._image.number)) == self._image_identity, 'Execution snapshot identity changed')
        _require(_hash(self._read_fd(self._image,MAX_BUILD,{0o500})) == self._policy['build_sha256'], 'Execution snapshot digest changed')
        return path

    def _read_capture(self, token, name):
        before = os.fstat(token.number)
        _require(_identity(before) == _identity(os.stat(name,dir_fd=self._artifacts.number,follow_symlinks=False)),
                 'Capture name replaced')
        data = self._read_fd(token,MAX_OUTPUT,{0o600},empty=True)
        _require(_identity(before) == _identity(os.stat(name,dir_fd=self._artifacts.number,follow_symlinks=False)),
                 'Capture changed during readback')
        return data

    def _spawn(self, argv, environment):
        # No shell, preexec_fn, untrusted env, pipes that could block cleanup,
        # unrelated inherited fds, timeout, kill, terminate or automatic retry.
        self._active()
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=self._stdout.number,
                                stderr=self._stderr.number, close_fds=True,
                                pass_fds=(self._root.number,self._bundle.number), env=environment)

    def _append(self, kind, data):
        self._active()
        self._ledger.append(kind, data)

    def run(self, *, bundle, build):
        _require(threading.current_thread() is self._owner, 'Wrong controlling thread')
        if self._busy:
            self._failed = True
            raise TransactionFault('Reentrant controller refused')
        _require(not self._attempted, 'Controller object already consumed')
        self._attempted = self._busy = True
        capsule = None
        normal = False
        try:
            self._stage = 'reserve'
            _require(platform.system() == 'Darwin', 'Only reviewed Mac fake executables supported')
            self._root = self._directory(Path(self._policy['registry_path']))
            self._root_ok()
            marker = self._acquire(os.open, SEAL, os.O_WRONLY|os.O_APPEND|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,
                                   0o600, dir_fd=self._root.number)
            self._ledger = _Ledger(self, marker)
            self._append('reserved', dict(policy_sha256=self._policy_sha, plan_sha256=self._policy['plan_sha256'],
                         build_sha256=self._policy['build_sha256'], registry_dev=self._policy['registry_dev'],
                         registry_ino=self._policy['registry_ino'], authorization='not-established'))
            self._stage = 'inputs'
            source = self._directory(Path(bundle))
            _require((os.fstat(source.number).st_dev,os.fstat(source.number).st_ino) !=
                     (self._policy['registry_dev'],self._policy['registry_ino']), 'Bundle must not be registry')
            capsule = self._read_leaf(source,'plan.bin',PLAN_SIZE)
            _require(_hash(capsule) == self._policy['plan_sha256'], 'Capsule pin mismatch')
            plan = parse_plan(capsule)
            _require(plan['offline_test'] is True and (plan['registry_dev'],plan['registry_ino']) ==
                     (self._policy['registry_dev'],self._policy['registry_ino']), 'Capsule lane/root mismatch')
            manifest = self._read_leaf(source,'manifest.json',128*1024)
            data = self._read_leaf(source,'offline-only.job',plan['job_bytes'])
            VerifiedJob(manifest,data,plan['manifest_sha256'],plan['job_sha256'],plan['job_bytes'])
            self._close(source)
            image_path = Path(build)
            _require(image_path.is_absolute(), 'Absolute source build required')
            source_build_dir = self._directory(image_path.parent)
            image = self._read_leaf(source_build_dir,image_path.name,MAX_BUILD,{0o700,0o500})
            self._close(source_build_dir)
            _require(_hash(image) == self._policy['build_sha256'], 'Reviewed fake build bytes mismatch')
            self._stage = 'snapshots'
            self._artifacts = self._new_directory(self._root,ARTIFACTS)
            self._bundle = self._new_directory(self._artifacts,'bundle')
            for name,content in (('plan.bin',capsule),('manifest.json',manifest),('offline-only.job',data)):
                self._close(self._new_file(self._bundle,name,content))
            self._close(self._new_file(self._artifacts,'policy.json',self._policy_bytes))
            writer = self._new_file(self._artifacts,'backend',image,0o500)
            self._image_identity = _identity(os.fstat(writer.number))
            self._close(writer)  # No writable executable fd survives into exec (ETXTBSY).
            self._image = self._acquire(os.open,'backend',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,
                                        dir_fd=self._artifacts.number)
            _require(_identity(os.fstat(self._image.number)) == self._image_identity, 'Snapshot changed on reopen')
            self._stdout = self._new_file(self._artifacts,'stdout.bin')
            self._stderr = self._new_file(self._artifacts,'stderr.bin')
            snapshot = self._image_ok()
            self._append('prepared', dict(approval=plan['approval'],job_sha256=plan['job_sha256'],
                         manifest_sha256=plan['manifest_sha256'],job_bytes=plan['job_bytes'],
                         snapshot_sha256=_hash(image),snapshot_dev=self._image_identity[0],snapshot_ino=self._image_identity[1],
                         snapshot_bytes=len(image),exec_binding='private-verified-path-not-fd-exec'))
            environment = dict(PATH='/usr/bin:/bin',LANG='C',LC_ALL='C',TZ='UTC',
                               ASAN_OPTIONS='halt_on_error=1:symbolize=0',UBSAN_OPTIONS='halt_on_error=1:symbolize=0')
            environment.update({'M1136_TEST_'+k:str(v) for k,v in self._policy['faults'].items()})
            argv = [str(snapshot),'--execute','--service-window-confirmed','--usb-lifecycle-ack',
                    str(self._root.number),str(self._bundle.number),self._policy['plan_sha256']]
            self._stage = 'spawn-intent'
            _require(resource.getrlimit(resource.RLIMIT_CORE)[0] == 0, 'Dedicated parent must disable core dumps')
            self._append('spawn-intent', dict(plan_sha256=self._policy['plan_sha256'],build_sha256=self._policy['build_sha256'],
                         fault_settings=self._policy['faults'],stdio='private-regular-files',inherited_directories=2))
            self._image_ok(); self._active()
            self._stage = 'spawn'
            self._spawn_attempted = True  # Exception here is UNKNOWN, not proof of no child.
            self._child = self._spawn(argv, environment)
            self._spawn_returned = True
            self._pid = _integer(self._child.pid,1,2**31-1)
            self._append('spawn-returned', dict(pid=self._pid))
        except BaseException as exc:
            self._error(exc)
        # Independent of parent log health. Never lose the normal cleanup wait
        # merely because spawn receipt persistence failed. One wait, no retry.
        if self._child is not None:
            self._stage = 'wait'
            try:
                self._returncode = self._child.wait()
                _integer(self._returncode,-128,255)
                self._exit_observed = True
                if not self._failed: self._append('child-returned',dict(returncode=self._returncode))
            except BaseException as exc:
                self._error(exc)
        if self._exit_observed and capsule is not None:
            self._stage = 'receipts'
            try:
                self._image_ok()
                out = self._read_capture(self._stdout,'stdout.bin')
                err = self._read_capture(self._stderr,'stderr.bin')
                # Persist captures before making an outer observation claim.
                os.fsync(self._stdout.number); os.fsync(self._stderr.number); os.fsync(self._artifacts.number)
                native = self._read_leaf(self._root,parse_plan(capsule)['approval']+'.pjt',MAX_JOURNAL,empty=True)
                self._receipt_hashes = dict(stdout_sha256=_hash(out),stderr_sha256=_hash(err),native_sha256=_hash(native))
                observation = verify_fake_success(capsule,native,out,err,self._returncode,
                                                 fault_build=AUDITED_FAKE_BUILDS[self._policy['build_sha256']])
                if not self._failed:
                    self._append('receipts',dict(**self._receipt_hashes,**observation))
                    normal = True
            except BaseException as exc:
                self._error(exc)
        self._stage = 'end'
        if self._stop: self._error(TransactionFault('Stopped'))
        status = 'fake-normal-observed' if normal and not self._failed else 'unknown'
        # An end on an earlier prefix can describe failure but never upgrade it.
        if self._ledger is not None and not self._ledger.failed:
            try:
                # Failure receipt is permitted, but no new child/work is started.
                self._ledger.append('end',dict(status=status,child_exit_observed=self._exit_observed,
                                    returncode=self._returncode,errors=self._errors,global_gate_released=False,
                                    safe_to_retry=False,device_print_verified=False))
            except BaseException as exc:
                self._error(exc)
        self._stage = 'close'
        for descriptor in reversed(self._descriptors):
            try: self._close(descriptor)
            except BaseException as exc: self._error(exc)
        self._busy = False
        return dict(schema='m1136-offline-parent-result-v1',status='unknown' if self._failed or self._stop else status,
                    policy_sha256=self._policy_sha,spawn_attempted=self._spawn_attempted,spawn_returned=self._spawn_returned,
                    child_exit_observed=self._exit_observed,child_returncode=self._returncode,child_pid=self._pid,
                    stop_requested=self._stop,
                    child_may_exist_without_exit_receipt=self._spawn_attempted and not self._exit_observed,
                    descriptor_acquisition_uncertain=self._acquisition_unknown,close_uncertain=self._close_uncertain,
                    parent_journal_failed=bool(self._ledger and self._ledger.failed),
                    acknowledged_parent_records=0 if self._ledger is None else self._ledger.sequence,
                    receipt_hashes=self._receipt_hashes,errors=self._errors,global_gate_released=False,
                    safe_to_retry=False,device_print_verified=False,authorization='not-established',
                    running_image_attested=False,exec_binding='private-verified-path-not-fd-exec')
