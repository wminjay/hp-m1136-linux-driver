"""Local build-package and static assessment tests; no SSH, compiler or product execution."""
import base64
import io
import json
import tempfile
import unittest
from contextlib import ExitStack,redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import prepare_arm_gate_b1 as prep, print_arm_gate_build_only as b
from tools.assess_arm_gate_b1 import assess,binary_symbols

OLD=prep.ROOT/'analysis/reimplementation/print-usb/pi-v2-build/20261114-052202-412301/remote-evidence-reviewed/build-evidence'


def transcripts():
    logs={n:(OLD/('fake-cli-'+n+'.stdout')).read_text() for n in ('defined','undefined','header','attributes','dynamic')}
    logs.update(segments='      [Requesting program interpreter: /lib/ld-linux-armhf.so.3]\n',
                target='arm-linux-gnueabihf\n',version='12.2.0\n',compile='')
    # Synthetic tool-output model only, not symbols of the old CLI or a new ARM build.
    logs['defined']+='00010000 T pu_existing_fake_transaction_main\n'
    logs['undefined']+='         U getpid@GLIBC_2.4\n'
    return logs


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.pkg=Path(self.tmp.name).resolve(strict=True)/'pkg';self.info=prep.prepare(self.pkg);self.raw=(self.pkg/'sources.json').read_bytes()

    def test_fixed_and_deterministic(self):
        second=self.pkg.parent/'second';self.assertEqual(self.info,prep.prepare(second))
        for leaf in ('sources.json','build-stdin.py','package.json'):
            self.assertEqual((self.pkg/leaf).read_bytes(),(second/leaf).read_bytes())
        files=b.decode_bundle(self.raw,self.info['bundle_sha256']);self.assertEqual(len(files),10)
        self.assertTrue(all(n.endswith(('.c','.h','.txt')) for n in files))
        self.assertEqual(b.digest((self.pkg/'build-stdin.py').read_bytes()),self.info['stdin_sha256'])

    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):prep.prepare(self.pkg)
        self.assertEqual(self.raw,(self.pkg/'sources.json').read_bytes())

    def test_tampered_bundle(self):
        with self.assertRaises(ValueError):b.decode_bundle(self.raw,'0'*64)
        for key in ('extra','remove','content'):
            body=json.loads(self.raw);files=body['files']
            if key=='extra':files['../outside']='WA=='
            if key=='remove':del files['print_usb_fake.c']
            if key=='content':files['print_usb_linux.c']=files['print_usb_fake.c']
            raw=b.encode(body)
            with self.subTest(key=key),self.assertRaises(ValueError):b.decode_bundle(raw,b.digest(raw))

    def test_schema_duplicate(self):
        raw=self.raw.replace(b'"schema":',b'"schema":"bad","schema":')
        with self.assertRaises(ValueError):b.decode_bundle(raw,b.digest(raw))

    def test_no_build_on_other_platform(self):
        with patch.object(b.os,'uname',return_value=type('U',(),dict(sysname='Darwin',nodename='model',machine='arm64',release='model'))()),\
             patch.object(b.subprocess,'Popen',side_effect=AssertionError('unexpected tool')),\
             patch.object(b.Path,'mkdir',side_effect=AssertionError('unexpected output')),self.assertRaisesRegex(ValueError,'Pi build'):
            b.build_once(self.raw,self.info['bundle_sha256'])

    def simulate(self,fail=None):
        # Synthetic syscalls/tool returns; ROOT is still an exclusive real local directory.
        # Output marker is NOT executable code. No real compiler/inspector or child.
        root=self.pkg.parent/'build';calls=[];waits=[];logs=transcripts()
        u=type('U',(),dict(sysname='Linux',nodename='printpi',machine='armv6l',release='6.12.109+rpt-rpi-v6'))()
        with ExitStack() as stack:
            for obj,key,value in ((b,'ROOT',root),(b.os,'uname',lambda:u),(b.os,'geteuid',lambda:1000),
                                  (b.struct,'calcsize',lambda _:4),(b,'sys',type('Sys',(),dict(version_info=(3,11,2),
                                  flags=type('Flags',(),dict(isolated=True,no_site=True))(),dont_write_bytecode=True))()),
                                  (b.resource,'setrlimit',lambda *_:None)):
                stack.enter_context(patch.object(obj,key,value))
            oldstat=Path.lstat;oldread=b.stable_read
            def lstat(p):
                s=oldstat(p)
                if p in (root.parent,root.parent.parent):return type('S',(),dict(st_mode=0o40700,st_uid=1000))()
                return s
            def popen(argv,**kwargs):
                name,expected=b.recipe()[len(calls)];self.assertEqual(argv,expected);calls.append(name)
                self.assertEqual(kwargs['cwd'],root);self.assertNotIn('shell',kwargs)
                if name=='compile' and fail!=name:(root/b.PRODUCT).write_bytes(b'\x7fELFnonexecutable-model')
                kwargs['stdout'].write(logs[name].encode());rc=int(fail==name)
                class Child:
                    def wait(self):waits.append(name);return rc
                return Child()
            stack.enter_context(patch.object(Path,'lstat',lstat))
            stack.enter_context(patch.object(b,'stable_read',side_effect=lambda p,n:b'header' if p==b.HEADER else oldread(p,n)))
            stack.enter_context(patch.object(b,'HEADER_SHA',b.digest(b'header')))
            stack.enter_context(patch.object(b.subprocess,'Popen',side_effect=popen))
            with redirect_stdout(io.StringIO()):
                if fail:
                    with self.assertRaisesRegex(ValueError,'Tool failed'):b.build_once(self.raw,self.info['bundle_sha256'])
                else:b.build_once(self.raw,self.info['bundle_sha256'])
                with self.assertRaises(FileExistsError):b.build_once(self.raw,self.info['bundle_sha256'])
        self.assertEqual(calls,waits);return calls,root

    def test_one_shot_build_model(self):
        calls,root=self.simulate();self.assertEqual(calls,[n for n,_ in b.recipe()]);self.assertEqual((root/b.PRODUCT).stat().st_mode&0o777,0o400)
        self.assertEqual(json.loads((root/'result.json').read_bytes())['product_invocations'],0)

    def test_compile_failure_no_inspection_or_second_build(self):
        calls,root=self.simulate('compile');self.assertEqual(calls,['target','version','compile']);self.assertFalse((root/'result.json').exists())

    def test_recipe_never_invokes_product(self):
        r=b.recipe();self.assertEqual(len(r),9);self.assertEqual([a[0] for _,a in r],['/usr/bin/cc']*3+['/usr/bin/nm']*2+['/usr/bin/readelf']*4)
        flags=dict(r)['compile'];self.assertIn('-DPU_OFFLINE_TEST',flags);self.assertNotIn('-DPUJ_TEST_IO',flags)
        self.assertEqual(set(n for n in flags if n.endswith('.c')),{'print_usb_linux.c','print_usb_journal.c','print_usb_fake.c','print_fake_admission_main.c'})
        self.assertFalse(any(n.startswith('-l') for n in flags))


class StaticTests(unittest.TestCase):
    def test_expected_selected_model(self):
        self.assertFalse(b.audit(transcripts())['execution_authorized'])

    def test_actual_old_fake_is_not_gate(self):
        logs=transcripts();logs['defined']=(OLD/'fake-cli-defined.stdout').read_text()
        with self.assertRaisesRegex(ValueError,'gated symbol'):b.audit(logs)
        facts,symbols,imports=binary_symbols((OLD/'fake-cli').read_bytes())
        self.assertNotIn('pu_existing_fake_transaction_main',symbols);self.assertEqual(facts.needed,('libc.so.6',))
        self.assertNotIn('getpid',imports);self.assertEqual({x[7:] for x in symbols if x.startswith('libusb_')},b.USB)

    def test_static_refusals(self):
        for name,old,new in (('undefined','getpid','libusb_init'),('undefined','getpid','dlopen'),('undefined','getpid','execve'),
                            ('defined',' T libusb_init',' W libusb_init'),('header','EXEC','DYN'),('attributes','v6','v7'),
                            ('segments','armhf','no'),('dynamic','libc.so.6','libusb-1.0.so.0'),('dynamic','(INIT)','(RPATH)')):
            logs=transcripts();self.assertIn(old,logs[name]);logs[name]=logs[name].replace(old,new)
            with self.subTest(new=new),self.assertRaises(ValueError):b.audit(logs)

    def model_capture(self):
        logs=transcripts();records=[]
        for name,argv in b.recipe():
            records.append(b.encode(dict(event='tool-return',name=name,argv=argv,rc=0,stderr='',stdout=base64.b64encode(logs[name].encode()).decode())))
        # Mismatched historical image bytes deliberately test independent DATA rejection.
        image=(OLD/'fake-cli').read_bytes();records.append(b.encode(dict(event='compiled-data',root=str(b.ROOT),bundle_sha256='1'*64,
            bytes=len(image),sha256=b.digest(image),static_review=b.audit(logs),product_invocations=0,production_enabled=False,
            data=base64.b64encode(image).decode())))
        return records

    def test_returned_bytes_must_also_contain_gate(self):
        with self.assertRaisesRegex(ValueError,'Gate symbols absent'):
            assess(b''.join(self.model_capture()),b'',ssh_returncode=0,bundle_sha256='1'*64)

    def test_unknown_wait_or_partial_result_never_accepted(self):
        records=self.model_capture()
        for lines,code,err in ((records,None,b''),(records,False,b''),(records,0,b'x'),(records[:-1],0,b''),
                               ([records[1],records[0],*records[2:]],0,b'')):
            with self.assertRaises(ValueError):assess(b''.join(lines),err,ssh_returncode=code,bundle_sha256='1'*64)

    def test_truncated_elf_data_refused(self):
        with self.assertRaises(ValueError):binary_symbols((OLD/'fake-cli').read_bytes()[:100])

if __name__=='__main__':unittest.main()
