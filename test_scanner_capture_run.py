import contextlib
import ctypes
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from driver_reimplementation.scanner_capture_files import CaptureFiles,PixelSpool
from driver_reimplementation.scanner_capture_run import run
from driver_reimplementation.scanner_settings import ScanJobSettings,ScanRect
from driver_reimplementation.scanner_transport import ReadResult
from driver_reimplementation.scanner_transport_simulation import ScriptedBackend,ManualClock
from test_scanner_capture import frame,settings,stream
from tools.scan_capture_once import main


TEMPLATE=settings().to_wire()
RECT=ScanRect(0,0,100,100)


class CaptureRun(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.parent=Path(self.directory.name);self.output=self.parent/'attempt'
        self.clock=ManualClock();self.calls=[]

    def factory(self,query_payload=TEMPLATE,frames=None,query_reads=()):
        backends=[ScriptedBackend(self.clock,incoming=frame(6,query_payload).to_wire(),reads=query_reads),
                  ScriptedBackend(self.clock,incoming=b''.join(f.to_wire() for f in (frames or stream((b'abcXde',b'fY')))))]
        def make():
            result=backends[len(self.calls)];self.calls.append(result);return result
        return make

    def perform(self,factory,**kw):
        return run(self.output,TEMPLATE,RECT,factory,clock=self.clock,expected_width=3,expected_rows=2,**kw)

    def verify(self):
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode),0o700)
        manifest=json.loads((self.output/'manifest.json').read_bytes())
        for name,fact in manifest['files'].items():
            path=self.output/name;data=path.read_bytes()
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
            self.assertEqual(fact,dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
        events=[json.loads(line) for line in (self.output/'events.jsonl').read_bytes().splitlines()]
        self.assertEqual([e['sequence'] for e in events],list(range(len(events))))
        return events

    def test_complete_private_files_raw_frames_and_pgm(self):
        def before_lock():
            query, = self.calls
            self.assertEqual(query.events[-1][0], 'close')
            self.assertFalse((self.output/'command-000000.bin').exists())
        result=self.perform(self.factory(),before_lock=before_lock);self.assertEqual(result['result'],'scan-complete-and-closed')
        self.assertTrue(result['protocol_complete']);self.assertTrue(result['local_closed']);self.assertFalse(result['native_pending'])
        self.assertEqual((self.output/'image.pgm').read_bytes(),b'P5\n3 2\n255\nabcdef')
        self.assertEqual((self.output/'device-settings.bin').read_bytes(),TEMPLATE)
        self.assertEqual((self.output/'query-command.bin').read_bytes(),bytes.fromhex('4153500100000006000000000000000000000000000000000000000000000000'))
        events=self.verify()
        self.assertEqual([e['operation'] for e in events if e['event']=='command-intent'],[0,7,2,1])
        self.assertEqual(len(self.calls),2);self.assertEqual(self.calls[0].events[-1][0],'close')
        self.assertFalse((self.output/'pixels.partial').exists())

    def test_existing_output_never_reopens_or_retries_a_device(self):
        factory=self.factory();self.perform(factory);count=len(self.calls)
        with self.assertRaises(FileExistsError):self.perform(factory)
        self.assertEqual(len(self.calls),count)

    def test_changed_template_stops_before_scan_and_preserves_actual_reply(self):
        for offset, value in ((0x20, 1), (0x38, 0x100), (0x58, 99)):
            with self.subTest(offset=offset):
                self.output=self.parent/f'changed-{offset}'
                self.calls.clear()
                changed=ScanJobSettings.from_wire(TEMPLATE).with_words({offset:value}).to_wire()
                result=self.perform(self.factory(query_payload=changed))
                self.assertEqual(result['result'],'settings-changed-before-lock');self.assertFalse(result['scan_may_have_started'])
                self.assertTrue(result['local_closed']);self.assertEqual(len(self.calls),1)
                self.assertEqual((self.output/'device-settings.bin').read_bytes(),changed);self.verify()
                self.assertFalse((self.output/'image.pgm').exists())

    def test_prior_job_fields_are_replaced_before_matching_the_reviewed_set(self):
        changed=ScanJobSettings.from_wire(TEMPLATE).with_words(
            {0x0c:600,0x3c:10,0x40:9,0x44:8,0x48:750,0x4c:350,0x60:1}).to_wire()
        result=self.perform(self.factory(query_payload=changed))
        self.assertEqual(result['result'],'scan-complete-and-closed')
        self.assertEqual((self.output/'reviewed-template.bin').read_bytes(),TEMPLATE)
        self.assertEqual((self.output/'device-settings.bin').read_bytes(),changed)
        request=(self.output/'requested-settings.bin').read_bytes()
        self.assertEqual((self.output/'command-000001.bin').read_bytes()[32:],request)
        self.assertEqual(request,settings().with_words({0x0c:150,0x3c:6,0x40:0,0x44:0,0x48:100,0x4c:100,0x60:0}).to_wire())
        self.verify()

    def test_missing_pixel_bytes_remain_partial_without_a_completed_image(self):
        result=self.perform(self.factory(frames=stream((b'abcXdef',))))
        self.assertEqual(result['result'],'scan-not-completed');self.assertEqual(result['protocol_ownership'],'lock-acknowledged-release-unconfirmed')
        self.assertTrue(result['local_closed']);self.assertEqual((self.output/'pixels.partial').read_bytes(),b'abc')
        self.assertEqual(self.calls[1].events[-1][0],'close')
        self.assertFalse((self.output/'image.pgm').exists());self.verify()

    def test_captured_framing_fault_preserves_cause_and_exact_received_header(self):
        factory=self.factory(frames=stream((b'abcX',))[:7])
        def corrupt():
            backend=factory()
            if len(self.calls)==2:backend.incoming+=b'x'*32
            return backend
        result=self.perform(corrupt)
        self.assertEqual(result['transport_reason'],'Malformed scanner frame')
        self.assertEqual((self.output/'capture-fault-received.bin').read_bytes(),b'x'*32)
        self.assertEqual(result['protocol_ownership'],'lock-acknowledged-release-unconfirmed')
        self.assertTrue(result['local_closed'])
        self.assertFalse((self.output/'image.pgm').exists());self.verify()

    def test_unsettled_query_is_not_closed_and_is_reported_pending(self):
        result=self.perform(self.factory(query_reads=(ReadResult(b'',settled=False),)))
        self.assertTrue(result['native_pending']);self.assertFalse(result['query_local_closed']);self.assertEqual(len(self.calls),1)
        self.assertNotIn('close',[e[0] for e in self.calls[0].events]);self.verify()

    def test_cancel_before_open_does_not_create_backend(self):
        result=self.perform(self.factory(),stop=lambda:True)
        self.assertEqual(result['result'],'cancelled-before-open');self.assertFalse(self.calls);self.verify()

    def test_cancel_after_matching_get_never_opens_the_scan_channel(self):
        result=self.perform(self.factory(),stop=lambda: bool(self.calls))
        self.assertEqual(result['result'],'cancelled-after-settings')
        self.assertTrue(result['local_closed'] and result['query_local_closed'] and result['cancel_requested'])
        self.assertFalse(result['native_pending'] or result['scan_may_have_started'])
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.calls[0].events[-1][0],'close')
        events=[event['event'] for event in self.verify()]
        self.assertEqual(events[-3:],['settings-match-return','cancelled-after-settings','result-candidate'])
        self.assertNotIn('scan-channel-open-intent',events)
        self.assertFalse((self.output/'image.pgm').exists())

    def test_cancel_withdraws_unsent_lock_and_closes_local_context(self):
        result=self.perform(self.factory(),stop=lambda:len(self.calls)==2)
        self.assertEqual(result['result'],'scan-cancelled-and-closed');self.assertTrue(result['local_closed'])
        self.assertFalse(result['scan_may_have_started']);self.assertEqual([e[0] for e in self.calls[1].events],['claim','close']);self.verify()

    def test_cancel_drains_later_image_without_adding_it_to_pixels(self):
        frames=stream((b'abcX',b'defY'))
        frames=frames[:-1]+[frame(3),frame(1)]
        n=0
        def stop():
            nonlocal n
            n+=1;return n>=13
        result=self.perform(self.factory(frames=frames),stop=stop)
        self.assertEqual(result['result'],'scan-cancelled-and-closed');self.assertTrue(result['local_closed'])
        self.assertEqual((self.output/'pixels.partial').read_bytes(),b'abc')
        self.assertFalse((self.output/'image.pgm').exists());events=self.verify()
        self.assertEqual([e['operation'] for e in events if e['event']=='command-intent'],[0,7,2,3,1])

    def test_failed_file_write_does_not_create_a_success_manifest(self):
        original=CaptureFiles.put_chunks
        def put_chunks(instance,name,size,chunks):
            if name=='frame-000006.bin':raise OSError('injected disk failure')
            return original(instance,name,size,chunks)
        with mock.patch.object(CaptureFiles,'put_chunks',put_chunks):
            with self.assertRaises(OSError):self.perform(self.factory())
        self.assertFalse((self.output/'manifest.json').exists());self.assertTrue((self.output/'events.jsonl').exists())
        self.assertEqual([event[0] for event in self.calls[-1].events][-1],'close')
        self.assertFalse((self.output/'command-000003.bin').exists())

    def test_observation_batch_finishes_before_receipt(self):
        def sync(fd):
            self.assertEqual(self.output.stat().st_ino, os.fstat(fd).st_ino)
            self.assertTrue((self.output/'frame-000000.bin').exists())
            self.assertFalse((self.output/'manifest.json').exists())
            return 0

        with mock.patch('driver_reimplementation.scanner_capture_files.filesystem_sync', return_value=mock.Mock(side_effect=sync)) as get_sync:
            result = self.perform(self.factory())
        get_sync.return_value.assert_called_once()
        self.assertEqual(result['result'], 'scan-complete-and-closed')
        self.verify()

    def test_observation_sync_failure_prevents_success_receipt(self):
        def sync(fd):
            ctypes.set_errno(errno.EIO)
            return -1

        with mock.patch('driver_reimplementation.scanner_capture_files.filesystem_sync', return_value=sync):
            with self.assertRaises(OSError) as error:
                self.perform(self.factory())
        self.assertEqual(error.exception.errno, errno.EIO)
        self.assertFalse((self.output/'manifest.json').exists())

    def test_each_persisted_native_batch_drains_without_reusing_absolute_indices(self):
        incoming=b''.join(f.to_wire() for f in stream((b'abcXde',b'fY')))
        durable=set()
        owner=self

        class RecordedBackend(ScriptedBackend):
            def __init__(self, clock):
                super().__init__(clock,incoming=incoming)
                self.history=[]
                self.discarded=0
                self.drains=0

            def read(self, handle, max_bytes, timeout_ms):
                result=super().read(handle,max_bytes,timeout_ms)
                fact=dict(raw_count=len(result.data))
                self.history.append(SimpleNamespace(operation='read',result=0,native=fact,data=result.data))
                return result

            def discard_history(self,count):
                indices=range(self.discarded,self.discarded+count)
                owner.assertTrue(all(index in durable for index in indices))
                del self.history[:count]
                self.discarded+=count
                self.drains+=1

        capture=RecordedBackend(self.clock)
        contexts=iter((ScriptedBackend(self.clock,incoming=frame(6,TEMPLATE).to_wire()),capture))
        def sync(_fd):
            for line in (self.output/'events.jsonl').read_bytes().splitlines():
                event=json.loads(line)
                if event['event']=='native-return' and event['context']=='capture':
                    durable.add(event['index'])
            return 0

        with (mock.patch('driver_reimplementation.scanner_capture_run.OBSERVATION_BATCH_BYTES',1024),
              mock.patch('driver_reimplementation.scanner_capture_files.filesystem_sync',return_value=sync)):
            result=self.perform(lambda:next(contexts))
        self.assertEqual(result['result'],'scan-complete-and-closed')
        self.assertEqual(capture.history,[])
        self.assertGreater(capture.drains,1)
        events=[event for event in self.verify() if event['event']=='native-return' and event['context']=='capture']
        self.assertEqual([event['index'] for event in events],list(range(capture.discarded)))
        self.assertEqual(result['native_context_records'],dict(capture=len(events)))
        self.assertEqual(b''.join((self.output/event['data_file']).read_bytes() for event in events),incoming)

    def test_corrupted_pixel_spool_does_not_earn_a_receipt(self):
        original=PixelSpool.save
        def save(spool,name,prefix=b''):
            os.pwrite(spool.file.fileno(),b'x',0)
            return original(spool,name,prefix)
        with mock.patch.object(PixelSpool,'save',save):
            with self.assertRaisesRegex(OSError,'differs from captured rows'):
                self.perform(self.factory())
        self.assertFalse((self.output/'manifest.json').exists())
        self.assertEqual(self.calls[-1].events[-1][0],'close')

    def test_local_short_writes_complete_their_known_suffix(self):
        import os
        original=os.write
        def short(fd,data):return original(fd,data[:max(1,len(data)//2)])
        with mock.patch('driver_reimplementation.scanner_capture_files.os.write',side_effect=short):
            result=self.perform(self.factory())
        self.assertEqual(result['result'],'scan-complete-and-closed');self.verify()

    def test_cli_plan_has_no_library_load_output_creation_or_service_operations(self):
        source=self.parent/'template.bin';source.write_bytes(TEMPLATE)
        args=['--template',str(source),'--template-sha256',hashlib.sha256(TEMPLATE).hexdigest(),
              '--library',str(self.parent/'does-not-exist.so'),'--library-sha256','0'*64,'--address','4',
              '--roi','0','0','100','100','--output',str(self.output)]
        out=io.StringIO()
        with mock.patch('ctypes.CDLL',side_effect=AssertionError('must not load')),mock.patch('tools.scan_capture_once.require_paused',side_effect=AssertionError('must not query')):
            with contextlib.redirect_stdout(out):self.assertEqual(main(args),0)
        self.assertEqual(json.loads(out.getvalue())['result'],'scan-plan-only');self.assertFalse(self.output.exists())

    def test_cli_plans_full_75_300_and_bounded_600_dpi(self):
        source=self.parent/'template.bin';source.write_bytes(TEMPLATE)
        args=['--template',str(source),'--template-sha256',hashlib.sha256(TEMPLATE).hexdigest(),
              '--library',str(self.parent/'absent.so'),'--library-sha256','0'*64,'--address','4',
              '--output',str(self.output)]
        full = ['0','0','1169','826']
        crop = ['100','200','500','600']
        for mode, dpi, roi in (('Gray8',75,full),('RGB8',75,full),('Gray8',300,full),('RGB8',300,full),
                               ('Gray8',600,crop),('RGB8',600,crop)):
            with self.subTest(mode=mode,dpi=dpi), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(args+['--mode',mode,'--dpi',str(dpi),'--roi',*roi]),0)
                receipt=json.loads(out.getvalue())
                self.assertEqual(receipt['plan']['resolution_dpi'],dpi)
                self.assertEqual(receipt['plan']['rect'],list(map(int,roi)))
                self.assertFalse(receipt['device_opened'] or receipt['native_library_loaded'])
        with self.assertRaisesRegex(ValueError,'pixel budget'):
            main(args+['--mode','RGB8','--dpi','300','--roi',*full,
                       '--expected-width','10000','--expected-rows','10000'])
        with self.assertRaisesRegex(ValueError,'pixel budget'):
            main(args+['--mode','RGB8','--dpi','600','--roi',*full])
        self.assertFalse(self.output.exists())

    def test_cli_returns_130_and_settles_after_cancellation_in_settings(self):
        receipt=self.perform(self.factory(),stop=lambda:bool(self.calls))
        source=self.parent/'template.bin';source.write_bytes(TEMPLATE)
        args=['--template',str(source),'--template-sha256',hashlib.sha256(TEMPLATE).hexdigest(),
              '--library',str(source),'--library-sha256','0'*64,'--address','4',
              '--roi','0','0','100','100','--output',str(self.output),'--source-kind','empty','--execute']
        out=io.StringIO()
        with contextlib.ExitStack() as stack:
            lease=stack.enter_context(mock.patch('tools.scan_capture_once.usb_lease')).return_value.__enter__.return_value
            for target in ('require_paused','resource.setrlimit','os.umask'):
                stack.enter_context(mock.patch('tools.scan_capture_once.'+target))
            stack.enter_context(mock.patch('driver_reimplementation.scanner_linux.Library'))
            stack.enter_context(mock.patch('tools.scan_capture_once.run',return_value=receipt))
            stack.enter_context(contextlib.redirect_stdout(out))
            self.assertEqual(main(args),130)
        self.assertEqual(json.loads(out.getvalue())['result'],'cancelled-after-settings')
        lease.begin.assert_called_once_with('scan-query')
        lease.settle.assert_called_once_with()


if __name__=='__main__':unittest.main()
