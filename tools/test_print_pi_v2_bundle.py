#!/usr/bin/env python3
"""Local-only v2 package/command boundary tests; no SSH or real USB."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import print_pi_v2_build_check as runner
import prepare_print_pi_v2_bundle as builder
from inspect_print_usb import ALLOWED


class BundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix='m1136-pi-v2-package-')
        cls.base=Path(cls.temp.name).resolve();cls.base.chmod(0o700)
        cls.report=builder.prepare(cls.base/'original')

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def setUp(self):
        self.root=self.base/self._testMethodName
        shutil.copytree(self.base/'original/bundle',self.root)
        self.sha=self.report['manifest_sha256']

    def verify(self):return runner.verify_bundle(self.root,self.sha)

    def update(self,change):
        path=self.root/'manifest.json';m=json.loads(path.read_text());change(m)
        path.write_text(json.dumps(m));self.sha=runner.digest(path)

    def test_roundtrip_seventeen_source_only_files(self):
        self.assertEqual(len(self.verify()['files']),17)
        self.assertEqual(set(self.verify()['files']),runner.FILES)
        self.assertFalse(self.report['pi_contacted'] or self.report['uploaded'] or self.report['production_executed'])
        self.assertFalse(any('parent_rehearsal' in name or 'scans/' in name or name.endswith('.so') for name in runner.FILES))
        self.assertNotIn('driver_reimplementation/native/print_usb_main.c',runner.FILES)

    def test_archive_exact_regular_members(self):
        with tarfile.open(self.report['archive']) as archive:
            members=archive.getmembers();self.assertEqual(len(members),18)
            self.assertEqual({m.name for m in members},{'bundle/'+name for name in runner.FILES|{'manifest.json'}})
            self.assertTrue(all(m.isreg() and m.mode==0o600 and m.uid==m.gid==0 for m in members))
            for m in members:
                self.assertEqual(archive.extractfile(m).read(),(self.base/'original'/m.name).read_bytes())

    def test_missing_source(self):
        (self.root/'tools/print_usb_fake.c').unlink()
        with self.assertRaises(ValueError):self.verify()

    def test_extra_directory_not_descended(self):
        (self.root/'scans').mkdir(mode=0o700)
        (self.root/'scans/do-not-open').write_bytes(b'synthetic negative fixture only')
        original=runner.read_regular;seen=[]
        def reading(path,**kwargs):seen.append(path);return original(path,**kwargs)
        with patch.object(runner,'read_regular',side_effect=reading):
            with self.assertRaises(ValueError):self.verify()
        self.assertFalse(any('scans' in p.parts for p in seen))

    def test_extra_file(self):
        (self.root/'extra').write_bytes(b'unlisted')
        with self.assertRaises(ValueError):self.verify()

    def test_source_tamper(self):
        (self.root/'tools/print_usb_fake.c').write_bytes(b'changed')
        with self.assertRaises(ValueError):self.verify()

    def test_symlink_leaf(self):
        path=self.root/'test_print_usb_audit.c';path.unlink();path.symlink_to(self.base/'original/bundle/test_print_usb_audit.c')
        with self.assertRaises(ValueError):self.verify()

    def test_symlink_directory(self):
        shutil.rmtree(self.root/'tools');(self.root/'tools').symlink_to(self.base/'original/bundle/tools')
        with self.assertRaises(ValueError):self.verify()

    def test_symlink_root(self):
        alias=self.base/'root-alias';alias.symlink_to(self.root)
        with self.assertRaises(ValueError):runner.verify_bundle(alias,self.sha)

    def test_hardlink_leaf(self):
        path=self.root/'test_print_usb_audit.c';path.unlink();os.link(self.base/'original/bundle/test_print_usb_audit.c',path)
        try:
            with self.assertRaises(ValueError):self.verify()
        finally:path.unlink()

    def test_fifo_rejected_without_open(self):
        path=self.root/'test_print_usb_audit.c';path.unlink();os.mkfifo(path,0o600)
        with self.assertRaises(ValueError):self.verify()

    def test_modes_not_repaired(self):
        path=self.root/'tools/print_usb_fake.c';path.chmod(0o644)
        with self.assertRaises(ValueError):self.verify()
        self.assertEqual(path.stat().st_mode&0o777,0o644)
        path.chmod(0o600);self.root.chmod(0o755)
        with self.assertRaises(ValueError):self.verify()
        self.assertEqual(self.root.stat().st_mode&0o777,0o755)

    def test_invalid_digest_and_manifest_tamper(self):
        for pin in ('X'*64,'0'*63,'0'*65,None):
            with self.assertRaises(ValueError):runner.verify_bundle(self.root,pin)
        with (self.root/'manifest.json').open('ab') as f:f.write(b' ')
        with self.assertRaises(ValueError):self.verify()

    def test_strict_json_duplicate_float_constant_depth(self):
        for data in (b'{"x":1,"x":2}',b'{"x":1.0}',b'{"x":NaN}',b'['*4000+b']'*4000,b'x'*32769,b''):
            with self.assertRaises(ValueError):runner.strict_json(data)

    def test_explicit_json_depth_boundary_not_brackets_in_strings(self):
        runner.strict_json(b'['*16+b'0'+b']'*16)
        with self.assertRaises(ValueError):runner.strict_json(b'['*17+b'0'+b']'*17)
        self.assertEqual(runner.strict_json(b'{"text":"[[[[[[[[[[[[[[[[["}'),{'text':'['*17})

    def test_manifest_unknown_fields(self):
        self.update(lambda m:m.update(extra=True))
        with self.assertRaises(ValueError):self.verify()

    def test_manifest_metadata_bool_size(self):
        self.update(lambda m:m['files']['BUILD-ONLY.md'].update(bytes=True))
        with self.assertRaises(ValueError):self.verify()

    def test_manifest_traversal_or_missing_key(self):
        self.update(lambda m:m['files'].update({'../outside':{'bytes':1,'sha256':'0'*64}}))
        with self.assertRaises(ValueError):self.verify()

    def test_wrong_schema_baseline_purpose(self):
        original=(self.root/'manifest.json').read_bytes()
        for key in ('schema','baseline_sha256','purpose'):
            (self.root/'manifest.json').write_bytes(original)
            self.update(lambda m:m.update({key:'wrong'}))
            with self.assertRaises(ValueError):self.verify()

    def test_self_consistent_wrong_fixture_job(self):
        name='fixtures/offline-synthetic.job';path=self.root/name;data=bytearray(path.read_bytes());data[0]^=1;path.write_bytes(data)
        self.update(lambda m:m['files'][name].update(sha256=runner.digest(path)))
        with self.assertRaises(ValueError):self.verify()

    def test_self_consistent_wrong_fixture_manifest(self):
        name='fixtures/manifest.json';path=self.root/name;path.write_bytes(b'{}')
        self.update(lambda m:m['files'][name].update(bytes=2,sha256=runner.digest(path)))
        with self.assertRaises(ValueError):self.verify()

    def test_no_overwrite(self):
        before=runner.digest(self.base/'original/print-pi-v2-build-only.tar.gz')
        with self.assertRaises(ValueError):builder.prepare(self.base/'original')
        self.assertEqual(before,runner.digest(self.base/'original/print-pi-v2-build-only.tar.gz'))

    def test_default_verify_starts_no_process(self):
        args=['runner',str(self.root),'--manifest-sha256',self.sha]
        with patch.object(sys,'argv',args),patch.object(subprocess,'run',side_effect=AssertionError('No child permitted')),contextlib.redirect_stdout(io.StringIO()) as output:
            runner.main()
        self.assertFalse(json.loads(output.getvalue())['subprocesses_started'])

    def test_wrong_platform_arch_width_before_output_or_subprocess(self):
        for system,machine,width in (('Darwin','arm64',8),('Linux','armv7l',4),('Linux','armv6l',8)):
            destination=self.base/('must-not-create-'+system+machine+str(width))
            with patch.object(runner.platform,'system',return_value=system),patch.object(runner.platform,'machine',return_value=machine),patch.object(runner.struct,'calcsize',return_value=width),patch.object(subprocess,'run',side_effect=AssertionError('No subprocess')):
                with self.assertRaises(ValueError):runner.execute(self.root,destination,self.sha)
            self.assertFalse(destination.exists())

    def test_changed_installed_library_before_output_or_subprocess(self):
        header=self.base/'fake-header';header.write_bytes(b'not reviewed');library=self.base/'fake-library';library.write_bytes(b'not reviewed')
        destination=self.base/'no-build'
        with patch.object(runner.platform,'system',return_value='Linux'),patch.object(runner.platform,'machine',return_value='armv6l'),patch.object(runner.struct,'calcsize',return_value=4),patch.object(runner,'HEADER',header),patch.object(runner,'LIBRARY',library),patch.object(subprocess,'run',side_effect=AssertionError('No subprocess')):
            with self.assertRaises(ValueError):runner.execute(self.root,destination,self.sha)
        self.assertFalse(destination.exists())

    def modeled_execute(self, *, fail_compile=False):
        # Exercise Linux orchestration as a PURE subprocess model. All compiler,
        # readelf/nm and shell calls are mocked; generated files are nonexecutables.
        out=self.base/(self._testMethodName+'-output')
        header=self.base/(self._testMethodName+'-header');header.write_bytes(b'modeled header')
        library=self.base/(self._testMethodName+'-library');library.write_bytes(b'modeled library')
        boundary=BoundaryTests();boundary.setUp();calls=[]
        def process(command,**kwargs):
            calls.append(command)
            self.assertNotIn('production-build-only/m1136-print-usb',command[0])
            program=command[0];data=b''
            if program=='/usr/bin/cc':
                if '--version' in command:data=b'modeled compiler\n'
                elif '-dumpmachine' in command:data=b'arm-linux-gnueabihf\n'
                else:
                    if fail_compile:raise subprocess.TimeoutExpired(command,180,output=b'modeled partial stdout',stderr=b'modeled diagnostic')
                    Path(command[-1]).write_bytes(('NONEXECUTABLE MODEL '+command[-1]).encode())
            elif program=='/usr/bin/pkg-config':data=b'1.0.26\n'
            elif program=='/bin/sh':
                directory=Path(command[-1]);directory.mkdir(mode=0o700)
                (directory/'m1136-print-usb').write_bytes(b'NONEXECUTABLE MODEL production_policy_not_enabled')
            elif program=='/usr/bin/readelf':
                data={'-h':boundary.header,'-A':boundary.attributes,'-d':boundary.dynamic}[command[1]].encode()
                if command[1]=='-d' and 'production-build-only' in command[-1]:data+=b'(NEEDED) Shared library: [libusb-1.0.so.0]\n'
            elif program=='/usr/bin/nm':
                if 'production-build-only' in command[-1]:
                    data=b'' if '-g' in command else ('\n'.join(' U '+s for s in runner.USB_SYMBOLS)).encode()
                else:
                    data=(boundary.defined if '-g' in command else boundary.undefined).encode()
                    if '-g' in command and command[-1].endswith('/fault-cli'):data+=b'\n00010000 T puj_test_write\n'
            else:self.fail('No native execution permitted in orchestration model')
            return subprocess.CompletedProcess(command,0,data,b'')
        with patch.object(runner.platform,'system',return_value='Linux'),patch.object(runner.platform,'machine',return_value='armv6l'),patch.object(runner.struct,'calcsize',return_value=4),patch.object(runner,'HEADER',header),patch.object(runner,'LIBRARY',library),patch.object(runner,'HEADER_SHA',runner.digest(header)),patch.object(runner,'LIBRARY_SHA',runner.digest(library)),patch.object(subprocess,'run',side_effect=process),patch.object(runner,'smoke_tests',return_value={'orchestration_model_only':True}):
            if fail_compile:
                with self.assertRaises(subprocess.TimeoutExpired):runner.execute(self.root,out,self.sha)
                return out,calls,None
            return out,calls,runner.execute(self.root,out,self.sha)

    def test_linux_orchestration_model_production_static_only(self):
        out,calls,report=self.modeled_execute()
        self.assertEqual(report['phase'],'build_and_fake_tests_passed')
        self.assertEqual(len(report['fake_audits']),5)
        self.assertFalse(report['production_executed'] or report['real_libusb_executed'])
        self.assertTrue((out/'report.json').exists())
        self.assertEqual(sum(c[0]=='/bin/sh' for c in calls),1)

    def test_linux_compile_timeout_model_preserves_and_stops(self):
        out,calls,_=self.modeled_execute(fail_compile=True)
        self.assertFalse((out/'report.json').exists())
        self.assertEqual((out/'compile-audit-tests.stdout').read_bytes(),b'modeled partial stdout')
        last=json.loads(sorted(out.glob('report-*.json'))[-1].read_text())
        self.assertEqual(last['phase'],'failed');self.assertEqual(last['phase_at_error'],'compile-audit-tests')
        self.assertEqual(sum('-o' in c for c in calls),1)
        self.assertFalse(any(c[0]=='/bin/sh' for c in calls))

    def test_plan_layout_and_root_binding(self):
        output=self.base/'plans';output.mkdir(mode=0o700)
        registry,bundle,plan=runner.prepare_case(self.root,output,'one')
        self.assertEqual(len(plan),280);self.assertEqual(plan[:9],b'M1136P1\0\1')
        self.assertEqual(struct.unpack_from('>III',plan,12),(56455,100,1000))
        self.assertEqual(struct.unpack_from('>QQ',plan,264),(registry.stat().st_dev,registry.stat().st_ino))
        self.assertEqual(plan[36:46],b'TEST-M1136')
        self.assertEqual(plan[200:232].hex(),runner.MANIFEST_SHA)
        self.assertEqual(plan[232:264].hex(),runner.FIXTURE_SHA)
        self.assertEqual((bundle/'plan.bin').read_bytes(),plan)


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.defined='\n'.join('00010000 T '+s for s in sorted(runner.USB_SYMBOLS|{'pu_test_clock'}))
        self.undefined='         U malloc@GLIBC_2.4\n         U free@GLIBC_2.4\n'
        self.header="Class: ELF32\nData: 2's complement, little endian\nMachine: ARM\nFlags: Version5 EABI, hard-float ABI\n"
        self.attributes='Tag_CPU_arch: v6\n';self.dynamic='(NEEDED) Shared library: [libc.so.6]\n'

    def test_symbols_match_reviewed_api(self):
        self.assertEqual(runner.USB_SYMBOLS,ALLOWED);runner.audit_symbols(self.defined,self.undefined)

    def test_missing_weak_extra_or_duplicate_usb_symbols(self):
        for defined in (self.defined.replace('T libusb_init','W libusb_init'),self.defined+'\n00010000 T libusb_reset_device',
                        self.defined+'\n00010000 T libusb_init',self.defined.replace('T pu_test_clock','T other_clock')):
            with self.assertRaises(ValueError):runner.audit_symbols(defined,self.undefined)

    def test_undefined_device_loader_process_imports(self):
        for name in ('libusb_init','dlopen','dlsym','ioctl','system','execve','execveat','posix_spawn','posix_spawnp','fork','vfork','popen','syscall'):
            with self.assertRaises(ValueError):runner.audit_symbols(self.defined,self.undefined+' U '+name+'@GLIBC_2.4\n')

    def test_macho_normalization_is_not_elf_platform_override(self):
        defined=self.defined.replace(' T ',' T _');undefined=' U _malloc\n'
        runner.audit_symbols(defined,undefined,mac=True)
        with self.assertRaises(ValueError):runner.audit_symbols(defined,undefined)
        with self.assertRaises(ValueError):runner.audit_symbols(defined,undefined+' U _dlopen\n',mac=True)

    def test_armv6_only(self):
        runner.audit_elf(self.header,self.attributes,self.dynamic)
        for header,attrs in ((self.header.replace('ELF32','ELF64'),self.attributes),(self.header,'Tag_CPU_arch: v7\n'),
                             (self.header.replace('hard-float','soft-float'),self.attributes)):
            with self.assertRaises(ValueError):runner.audit_elf(header,attrs,self.dynamic)

    def test_dynamic_dependencies_search_paths(self):
        for dynamic in ('',self.dynamic+'(NEEDED) Shared library: [libusb-1.0.so.0]\n',
                        self.dynamic+'(NEEDED) Shared library: [libunexpected.so]\n',self.dynamic+'(RPATH) [/tmp]\n',self.dynamic+'(RUNPATH) [/tmp]\n'):
            with self.assertRaises(ValueError):runner.audit_elf(self.header,self.attributes,dynamic)
        runner.audit_elf(self.header,self.attributes,self.dynamic+'(NEEDED) Shared library: [libusb-1.0.so.0]\n',production=True)

    def test_recipes_only_offline_fake_never_libusb_link(self):
        recipes=runner.build_commands(Path('/source'),Path('/out'),runner.HEADER)
        self.assertEqual(set(recipes),{'audit-tests','required-tests','journal-tests','fake-cli','fault-cli'})
        for name,args in recipes.items():
            self.assertIn('-DPU_OFFLINE_TEST',args);self.assertIn('-Werror',args);self.assertIn('-march=armv6',args)
            self.assertIn('/source/tools/print_usb_fake.c',args)
            self.assertFalse(any('-lusb' in a or 'production-build-only' in a for a in args))
            self.assertEqual('-DPUJ_TEST_IO' in args,name=='fault-cli')
        self.assertNotIn('print_parent_rehearsal.py',' '.join(' '.join(a) for a in recipes.values()))

    def test_production_never_execution_allowed(self):
        for flags in ([],['--help'],['--execute']):
            with self.assertRaises(ValueError):runner.permitted_command(['/out/production-build-only/m1136-print-usb',*flags],{})
        with self.assertRaises(ValueError):runner.permitted_command(['/usr/bin/systemctl','stop','cups'],{})

    def test_audited_binary_hash_rechecked(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'fake';path.write_bytes(b'synthetic nonexecutable hash fixture')
            audited={str(path):runner.digest(path)};runner.permitted_command([str(path)],audited)
            path.write_bytes(b'changed')
            with self.assertRaises(ValueError):runner.permitted_command([str(path)],audited)

    def test_result_types_not_bool_integer_aliases(self):
        runner.expect(b'{"x":0}',{'x':0})
        with self.assertRaises(ValueError):runner.expect(b'{"x":false}',{'x':0})

    def test_journal_header_chain_and_partial_prefix(self):
        plan=bytes(280);header=b'M1136J1\0'+plan;header+=hashlib.sha256(header).digest()
        result=runner.inspect_test_journal(header,plan);self.assertEqual(result['records'],0)
        self.assertFalse(result['safe_to_retry'] or result['function_returned'])
        self.assertFalse(runner.inspect_test_journal(b'M1136J1',plan)['header_valid'])
        payload=b'{"kind":"function-returned","device_print_verified":false}'
        prefix=struct.pack('>II',0,len(payload));frame=prefix+hashlib.sha256(header[-32:]+prefix+payload).digest()+payload
        self.assertTrue(runner.inspect_test_journal(header+frame,plan)['function_returned'])
        for data in (header+frame[:-1],header+frame+b'x',header[:-1]+b'x',header+frame[:-1]+b'x'):
            with self.assertRaises(ValueError):runner.inspect_test_journal(data,plan)


if __name__=='__main__':unittest.main(verbosity=2)
