"""Real package and entry-marker I/O, modeled host/ownership/controller facts."""
from contextlib import contextmanager, ExitStack
import hashlib
import os
from pathlib import Path
import signal
import unittest
from unittest.mock import Mock, patch

from tools import print_first_page_entry as entry
from tools import print_first_page_control as control
from tools.test_print_first_page_issue import fixture as issue_fixture
from tools.test_print_first_page_control import Ownership

ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'analysis/reimplementation/print-usb/first-paper/20261115-042641/candidate/bundle'


def files(scope):
    result={n.replace('.','/')+'.py':(ROOT/(n.replace('.','/')+'.py')).read_bytes() for n in entry.SOURCES}
    result.update({'scope.json':scope,'root-payload.json':entry.client.payload_from_sources(
        {n:result[n.replace('.','/')+'.py'] for n in entry.client.MODULES}),
        'page/manifest.json':(ASSETS/'manifest.json').read_bytes(),'page/offline-only.job':(ASSETS/'offline-only.job').read_bytes()})
    return result


@contextmanager
def fixture():
    with issue_fixture() as f,ExitStack() as stack:
        (f.tree.anchor/'registry/parent.once').unlink()  # fresh private TEST registry only
        f.tree.uid=1000
        directory=f.tree.base.resolve()/'package';directory.mkdir(mode=0o700)
        content=files(f.scope)
        for name,data in content.items():
            path=directory/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(data);path.chmod(0o400)
        f.manifest=entry.package_manifest(content);f.pin=hashlib.sha256(f.manifest).hexdigest();f.directory=directory;f.content=content
        original=control.pinned_file
        def pinned(path,size,digest,uid,modes):
            if path==control.BACKEND:return b'model backend bytes',0o500
            with patch.object(control,'os',os):
                return original(path,size,digest,os.getuid(),modes)  # explicit ownership model only
        lexists=os.path.lexists
        def exists(path):
            text=str(path);prefix='/var/lib/m1136-first-page/'
            return lexists(f.tree.anchor/text[len(prefix):]) if text.startswith(prefix) else lexists(path)
        stack.enter_context(patch.object(control,'os',Ownership()))
        stack.enter_context(patch.object(control,'platform_check'))
        stack.enter_context(patch.object(control,'pinned_file',side_effect=pinned))
        stack.enter_context(patch.object(control,'runtime_specs',return_value=('explicit-model',)*7))
        stack.enter_context(patch.object(control,'address',return_value=4))
        stack.enter_context(patch.object(entry.window,'snapshot',return_value={n:{'ActiveState':'active'} for n in entry.window.UNITS}))
        stack.enter_context(patch.object(entry.os.path,'lexists',side_effect=exists))
        stack.enter_context(patch.object(entry.signal,'getsignal',return_value=signal.SIG_DFL))
        stack.enter_context(patch.object(entry.signal,'signal'))
        yield f


class Entry(unittest.TestCase):
    def test_readonly_review_uses_exact_package_and_does_not_consume_or_spawn(self):
        with fixture() as f,patch.object(control,'FirstPageController') as controller:
            result,_,_=entry.review(f.directory,f.manifest,expected_package_sha256=f.pin)
            self.assertEqual(result['result'],'fixed-first-page-review-returned')
            self.assertEqual(result['runtime_files'],7);self.assertEqual(result['root_invocations'],0)
            self.assertFalse(result['formal_attempt_consumed']);self.assertEqual(list((f.tree.anchor/'registry').iterdir()),[])
            self.assertFalse((f.directory/'entry.once').exists());controller.assert_not_called()

    def test_tampered_source_and_external_pin_fail_before_controller_or_marker(self):
        for case in ('source','pin'):
            with self.subTest(case=case),fixture() as f,patch.object(control,'FirstPageController') as controller:
                if case=='source':
                    leaf=f.directory/'tools/print_first_page_control.py';leaf.chmod(0o600);leaf.write_bytes(leaf.read_bytes()+b'\n')
                with self.assertRaises((entry.EntryFault,control.ControlFault)):
                    entry.execute(f.directory,f.manifest,expected_package_sha256=f.pin if case=='source' else '0'*64)
                self.assertFalse((f.directory/'entry.once').exists());controller.assert_not_called()

    def test_rehashed_root_payload_must_still_equal_the_exact_packaged_sources(self):
        with fixture() as f:
            path=f.directory/'root-payload.json';path.chmod(0o600);path.write_bytes(b'[]');path.chmod(0o400)
            f.content['root-payload.json']=b'[]';manifest=entry.package_manifest(f.content)
            with self.assertRaisesRegex(entry.EntryFault,'differs from packaged sources'):
                entry.verify_package(f.directory,manifest,hashlib.sha256(manifest).hexdigest())

    def test_existing_formal_reservation_rejects_review_without_touching_it(self):
        with fixture() as f:
            marker=f.tree.anchor/'registry/parent.once';marker.write_bytes(b'unknown prior operation')
            with self.assertRaisesRegex(entry.EntryFault,'already consumed'):
                entry.review(f.directory,f.manifest,expected_package_sha256=f.pin)
            self.assertEqual(marker.read_bytes(),b'unknown prior operation')

    def test_execute_consumes_entry_once_before_controller_and_refuses_a_second_invocation(self):
        with fixture() as f:
            model=Mock();model.run.return_value={'result':'unknown-no-retry'}
            def run(*args,**kw):
                self.assertTrue((f.directory/'entry.once').is_file())
                self.assertEqual(kw['reviewed_scope_sha256'],hashlib.sha256(f.scope).hexdigest())
                return {'result':'unknown-no-retry'}
            model.run.side_effect=run
            with patch.object(control,'FirstPageController',return_value=model):
                self.assertEqual(entry.execute(f.directory,f.manifest,expected_package_sha256=f.pin)['result'],'unknown-no-retry')
                before=(f.directory/'entry.once').read_bytes()
                with self.assertRaises(FileExistsError):entry.execute(f.directory,f.manifest,expected_package_sha256=f.pin)
                self.assertEqual((f.directory/'entry.once').read_bytes(),before);self.assertEqual(model.run.call_count,1)

    def test_lost_entry_sync_return_never_calls_controller(self):
        with fixture() as f:
            original=control.new_file;model=Mock()
            def lost(*args,**kwargs):original(*args,**kwargs);raise OSError('lost entry checkpoint return')
            with patch.object(control,'new_file',side_effect=lost),patch.object(control,'FirstPageController',return_value=model):
                with self.assertRaises(OSError):entry.execute(f.directory,f.manifest,expected_package_sha256=f.pin)
                self.assertTrue((f.directory/'entry.once').is_file());model.run.assert_not_called()


if __name__=='__main__':unittest.main()
