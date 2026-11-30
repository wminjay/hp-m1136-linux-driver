"""Configuration-only execution and independent no-START checks; no USB/root."""
import contextlib,hashlib,io,json,os,struct,tempfile,unittest
from pathlib import Path
from unittest import mock
from driver_reimplementation.scanner_configure import run,plan,ConfigurationBackend,header
from driver_reimplementation.scanner_capture import CaptureFault,SinglePageCapture,flatbed_settings
from driver_reimplementation.scanner_capture_run import run as capture_run
from driver_reimplementation.scanner_capture_profile import (CONFIGURE_1200, CONFIGURE_1200_RECT,
    CONFIGURE_1200_NATIVE_BYTES, CONFIGURE_1200_NATIVE_CALLS)
from driver_reimplementation.scanner_capture_files import encoded
from driver_reimplementation.scanner_settings import ScanJobSettings,ScanRect
from driver_reimplementation.scanner_transport import WriteResult,ReadResult
from driver_reimplementation.scanner_wire import Frame,WireHeader,MAGIC
from driver_reimplementation.scanner_transport_simulation import ManualClock
from test_scan_capture_verify import RecordedBackend
from test_scanner_capture import frame,settings
from tools.scan_configure_verify import verify
from tools.scan_configure_once import main
from tools.scan_configure_package import configuration_arguments

TEMPLATE=settings().to_wire();RECT=ScanRect(0,0,100,100)
# Exact settings body from the independent physical GET6 retained in
# scan-usb/settings-query/20261126-085232-19a34c.
OBSERVED=struct.pack('>25I',24,6,6,600,1,1,1,1,0,0,8,0,0,0,0,2,0,0,1100,850,0,0,1500,850,1)
ROI_1200=ScanRect(*CONFIGURE_1200_RECT)
class Configure(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.parent=Path(self.tmp.name);self.output=self.parent/'attempt';self.clock=ManualClock();self.used=[]
    def factory(self,*,template=TEMPLATE,frames=None,writes=(),read_sizes=(),canonical=False):
        def reply(op,payload=b''):
            return Frame(WireHeader((MAGIC,op,0,0,0,len(payload),0,0)),payload) if canonical else frame(op,payload)
        self.backends=[RecordedBackend(self.clock,incoming=reply(6,template).to_wire(),read_sizes=read_sizes),
                       RecordedBackend(self.clock,incoming=b''.join(f.to_wire() for f in (frames or [reply(0),reply(7),reply(1)])),writes=writes,read_sizes=read_sizes)]
        def make():b=self.backends[len(self.used)];self.used.append(b);return b
        return make
    def perform(self,**kw):return run(self.output,TEMPLATE,RECT,self.factory(**kw),clock=self.clock)
    def assess(self,result,wait=130):return verify(self.output,encoded(result),b'',wait,result['plan'],expected_ids=(os.geteuid(),os.getegid()))
    def operations(self):
        events=[json.loads(line) for line in (self.output/'events.jsonl').read_bytes().splitlines()]
        return [e['operation'] for e in events if e['event']=='command-intent']
    def test_configuration_ack_release_and_no_image(self):
        result=self.perform();self.assertTrue(result['configuration_complete']);self.assertFalse(result['scan_may_have_started']);self.assertEqual(result['guarded_segment_counts'],[1,4])
        self.assertEqual(self.operations(),[0,7,1]);self.assertEqual(self.assess(result)['classification'],'known-settings-acknowledged-released-without-start')
        self.assertFalse(any(p.suffix in ('.pgm','.partial') for p in self.output.iterdir()))
    def test_fragmented_control_responses(self):
        result=self.perform(read_sizes=(1,2,3,4,5)*100);self.assertTrue(result['configuration_complete']);self.assess(result)
    def test_changed_settings_close_before_lock(self):
        changed=settings().with_words({0x20:1}).to_wire()
        result=self.perform(template=changed);self.assertFalse(result['configuration_complete']);self.assertEqual(len(self.used),1)
        self.assertEqual(self.assess(result,2)['classification'],'known-settings-changed-before-lock');self.assertEqual(self.operations(),[])
    def test_prior_job_fields_leave_the_guarded_set_unchanged(self):
        previous=settings().with_words({0x0c:300,0x3c:10,0x48:90,0x60:1}).to_wire()
        result=self.perform(template=previous)
        self.assertTrue(result['configuration_complete'])
        self.assertEqual(self.operations(),[0,7,1])
        self.assertEqual(self.assess(result)['classification'],'known-settings-acknowledged-released-without-start')
    def test_guard_rejects_start_and_disallowed_constructor_before_io(self):
        backend=RecordedBackend(self.clock);guard=ConfigurationBackend(backend,(header(6),))
        with self.assertRaises(ValueError):guard.write(backend.handle,header(2),100)
        self.assertFalse(backend.events)
        with self.assertRaises(ValueError):ConfigurationBackend(backend,(header(2),))
    def test_guard_rejects_wrong_payload_and_repeat(self):
        backend=RecordedBackend(self.clock);guard=ConfigurationBackend(backend,(header(6),))
        guard.write(backend.handle,header(6),100)
        with self.assertRaises(ValueError):guard.write(backend.handle,header(6),100)
        self.assertEqual(len(backend.events),1)
    def test_short_set_does_not_retry_or_release_on_unknown_alignment(self):
        result=self.perform(writes=(WriteResult(32),WriteResult(32),WriteResult(99)))
        self.assertFalse(result['configuration_complete']);self.assertEqual(self.operations(),[0,7]);self.assertFalse(result['scan_may_have_started'])
        with self.assertRaises(ValueError):self.assess(result,2)
    def test_device_rejection_does_not_report_configuration_complete(self):
        result=self.perform(frames=[frame(0),Frame(WireHeader((MAGIC,7,0,0,1,0,0,0)),b'')])
        self.assertFalse(result['configuration_complete']);self.assertEqual(self.operations(),[0,7])
        with self.assertRaises(ValueError):self.assess(result,2)
    def test_missing_release_ack_does_not_report_cleanup(self):
        result=self.perform(frames=[frame(0),frame(7)])
        self.assertFalse(result['configuration_complete']);self.assertEqual(self.operations(),[0,7,1])
        self.assertTrue(result['local_closed'])
        self.assertEqual(result['protocol_ownership'],'lock-acknowledged-release-unconfirmed')
        with self.assertRaises(ValueError):self.assess(result,2)
    def test_unplanned_start_reply_is_not_an_acknowledgement(self):
        result=self.perform(frames=[frame(0),frame(2)])
        self.assertFalse(result['configuration_complete']);self.assertNotIn(2,self.operations())
    def test_existing_output_does_not_open_another_channel(self):
        make=self.factory();run(self.output,TEMPLATE,RECT,make,clock=self.clock)
        with self.assertRaises(FileExistsError):run(self.output,TEMPLATE,RECT,make,clock=self.clock)
        self.assertEqual(len(self.used),2)
    def test_scan_that_did_start_cannot_masquerade_as_configuration(self):
        make=self.factory(frames=[frame(0),frame(7),frame(2),frame(3),frame(1)])
        def stop():return any(event[0]=='write' and event[1]==header(2) for event in self.backends[1].events)
        result=capture_run(self.output,TEMPLATE,RECT,make,clock=self.clock,stop=stop)
        self.assertTrue(result['scan_may_have_started'])
        result.update(configuration_only=True,configuration_complete=True,guarded_segment_counts=[1,4])
        with self.assertRaises(ValueError):self.assess(result)
    def test_plan_does_not_load_library_create_output_or_query_services(self):
        path=self.parent/'template.bin';path.write_bytes(TEMPLATE)
        args=['--template',str(path),'--template-sha256',hashlib.sha256(TEMPLATE).hexdigest(),'--library',str(self.parent/'absent.so'),'--library-sha256','0'*64,'--address','4','--output',str(self.output),'--roi','0','0','100','100']
        out=io.StringIO()
        with mock.patch('ctypes.CDLL',side_effect=AssertionError('no load')),mock.patch('tools.scan_configure_once.require_paused',side_effect=AssertionError('no services')),contextlib.redirect_stdout(out):self.assertEqual(main(args),0)
        self.assertEqual(json.loads(out.getvalue())['result'],'scan-configuration-plan-only');self.assertFalse(self.output.exists())

    def test_1200_exact_observed_projection_and_one_use(self):
        make=self.factory(template=OBSERVED,read_sizes=(1,)*132,canonical=True)
        result=run(self.output,OBSERVED,ROI_1200,make,clock=self.clock,profile=CONFIGURE_1200)
        self.assertEqual(result['plan']['profile'],CONFIGURE_1200)
        self.assertEqual(result['plan']['settings_sha256'],
                         '0f39c347283ea86c02564aac6139fc00e2178d07f35984a53bd45c3f841d961d')
        self.assertEqual(configuration_arguments(result['plan']),
                         ['--profile',CONFIGURE_1200,'--device-lock','/var/lib/m1136-independent/usb.lease'])
        self.assertEqual(self.operations(),[0,7,1])
        checked=self.assess(result)
        self.assertTrue(checked['set_acknowledged'])
        self.assertFalse(checked['start_sent'])
        self.assertTrue(checked['protocol_released'])
        with self.assertRaises(FileExistsError):
            run(self.output,OBSERVED,ROI_1200,make,clock=self.clock,profile=CONFIGURE_1200)
        self.assertEqual(len(self.used),2)

    def test_1200_invalid_region_is_rejected_before_files_or_context(self):
        make=mock.Mock(side_effect=AssertionError('No native context'))
        for rect in (RECT,ScanRect(100,100,201,200),ScanRect(100,0,200,100)):
            with self.subTest(rect=rect),self.assertRaisesRegex(ValueError,'fixed Gray8 one-inch ROI'):
                run(self.output,OBSERVED,rect,make,clock=self.clock,profile=CONFIGURE_1200)
        self.assertFalse(self.output.exists())
        make.assert_not_called()
        self.assertEqual(plan(OBSERVED,ROI_1200)['resolution_dpi'],150)
        self.assertEqual(configuration_arguments(plan(OBSERVED,ROI_1200)),[])
        wrong_mode=dict(plan(OBSERVED,ROI_1200,profile=CONFIGURE_1200),mode='RGB8')
        with self.assertRaisesRegex(ValueError,'fixed Gray8 one-inch ROI'):
            configuration_arguments(wrong_mode)

    def test_1200_capture_path_cannot_send_start(self):
        make=self.factory(template=OBSERVED,canonical=True)
        with self.assertRaisesRegex(ValueError,'only through configuration'):
            capture_run(self.output,OBSERVED,ROI_1200,make,clock=self.clock,dpi=1200,profile=CONFIGURE_1200)
        self.assertEqual(self.used,[])
        self.assertFalse(self.output.exists())
        s=flatbed_settings(ScanJobSettings.from_wire(OBSERVED),ROI_1200,dpi=1200,profile=CONFIGURE_1200)
        backend=self.backends[1]
        capture=SinglePageCapture(s,backend,self.clock,profile=CONFIGURE_1200)
        capture.begin()
        for _ in range(4):
            capture.step()
        with self.assertRaisesRegex(CaptureFault,'prohibits START'):
            capture.step()
        self.assertEqual([event[1] for event in backend.events if event[0]=='write'],
                         [header(0),header(7,100),s.to_wire()])

    def test_1200_verifier_rejects_noncanonical_get_after_hash_reseal(self):
        result=run(self.output,OBSERVED,ROI_1200,self.factory(template=OBSERVED,canonical=True),clock=self.clock,
                   profile=CONFIGURE_1200)
        query=self.output/'query-command.bin'
        altered=bytearray(query.read_bytes())
        altered[11]=1
        query.write_bytes(altered)
        manifest=self.output/'manifest.json'
        facts=json.loads(manifest.read_bytes())
        facts['files'][query.name]['sha256']=hashlib.sha256(altered).hexdigest()
        raw=encoded(facts)
        manifest.write_bytes(raw)
        result['manifest_sha256']=hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError,'exact 1200 dpi GET command and reply'):
            self.assess(result)

    def test_1200_cli_pins_native_budgets_and_shared_lease(self):
        template=self.parent/'settings.bin'
        library=self.parent/'model.so'
        template.write_bytes(OBSERVED)
        library.touch()
        args=['--template',str(template),'--template-sha256',hashlib.sha256(OBSERVED).hexdigest(),
              '--library',str(library),'--library-sha256','0'*64,'--address','4','--output',str(self.output),
              '--roi',*map(str,CONFIGURE_1200_RECT),'--profile',CONFIGURE_1200,'--execute']
        with self.assertRaisesRegex(ValueError,'requires the shared device lease'):
            main(args)
        make=self.factory(template=OBSERVED,canonical=True)
        lease=mock.Mock()
        lock=self.parent/'usb.lease'
        out=io.StringIO()
        with (mock.patch('tools.scan_configure_once.require_paused'),
              mock.patch('tools.scan_configure_once.usb_lease',return_value=contextlib.nullcontext(lease)) as acquire,
              mock.patch('tools.scan_configure_once.resource.setrlimit'),mock.patch('tools.scan_configure_once.os.umask'),
              mock.patch('driver_reimplementation.scanner_linux.Library'),
              mock.patch('driver_reimplementation.scanner_linux.LinuxBackend',side_effect=lambda *a,**k:make()) as native,
              contextlib.redirect_stdout(out)):
            self.assertEqual(main([*args,'--device-lock',str(lock)]),130)
        acquire.assert_called_once_with(lock)
        lease.begin.assert_called_once_with('scan-settings')
        lease.settle.assert_called_once_with()
        self.assertEqual([call.kwargs for call in native.call_args_list],
                         [dict(byte_budget=CONFIGURE_1200_NATIVE_BYTES,call_budget=CONFIGURE_1200_NATIVE_CALLS)]*2)
        self.assertTrue(self.assess(json.loads(out.getvalue()))['set_acknowledged'])

if __name__=='__main__':unittest.main()
