"""Fixed query sequencing, failure stop, raw receipts and close verification."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from driver_reimplementation.management_run import (run,plan,QUERIES,PRODUCT_STATUS_QUERIES,
                                                     MEDIA_HANDLING_QUERIES,MEDIA_DETAILS_QUERIES,DISCOVERY_TREE_QUERIES,
                                                     SCANNER_STATUS_QUERIES,PRINTER_STATUS_QUERIES,
                                                     PRODUCT_CONFIG_QUERIES,PRODUCT_USAGE_QUERIES)
from driver_reimplementation.management_protocol import (product_status_reply,media_handling_reply,
                                                           discovery_tree_reply,scanner_status_reply,product_config_reply,
                                                           product_usage_reply)
from driver_reimplementation.scanner_transport import ClaimResult,ReadResult,WriteResult,CloseResult
from driver_reimplementation.scanner_capture_files import encoded
from tools.management_verify import verify
from tools.management_once import main
from test_media_details_fields import PREFIX as MEDIA_PREFIX, SUFFIX as MEDIA_SUFFIX

ROOT=Path(__file__).resolve().parent
REPLIES=(b'@PJL INQUIRE POWERSAVETIME\r\n15\r\n\x0c',b'@PJL INQUIRE INACTIVEOFFTIME\r\n0\r\n\x0c',
    b'@PJL INFO STATUS\r\nCODE=10407\r\nONLINE=TRUE\r\nDISPLAY="Ready"\r\n\x0c',b'@PJL INFO PAGECOUNT\r\n5740\r\n\x0c',
    (ROOT/'analysis/focused/fixtures/captured-consumables-http.bin').read_bytes())


class Fake:
    def __init__(self,channel,mode='normal',*,queries=QUERIES,replies=REPLIES):
        self.channel=channel;self.mode=mode;self.history=[];self.closed=False;self.possibly_inflight=False
        self.failed_claim_released=False
        self.queries=queries;self.replies=replies
        self.index=next(i for i,query in enumerate(queries) if query[1]==channel)-1;self.data=b'';self.writes=[]
    def record(self,op,data=b'',count=0,result=0):
        facts=dict(result=result,native_rc=0 if result==0 else -7,raw_count=count,count_known=int(op in ('read','write')),
            claim_attempted=1,claimed=1,release_attempted=int(op=='close'),release_returned=int(op=='close'),
            release_rc=0,close_returned=int(op=='close'),exit_returned=int(op=='close'))
        self.history.append(SimpleNamespace(operation=op,result=result,native=facts,data=data))
    def claim(self,timeout):
        self.record('open')
        if self.mode=='open-refused':
            self.closed=True;self.failed_claim_released=True;entry=self.history[-1];entry.result=6
            entry.native.update(result=6,claimed=0,close_returned=1,exit_returned=1)
            return ClaimResult(None,False,error='claim refused')
        if self.mode=='open-release':
            self.closed=True;entry=self.history[-1];entry.result=6
            entry.native.update(result=6,release_attempted=1,release_returned=1,release_rc=-1,close_returned=1,exit_returned=1)
            return ClaimResult(None,False,error='failed post-claim check and release')
        return ClaimResult(self,True)
    def write(self,handle,data,timeout):
        self.index+=1;self.writes.append(data);assert data==self.queries[self.index][2]
        if self.mode=='short':self.record('write',count=7,result=-1);return WriteResult(7,error='timeout')
        push=b'@PJL USTATUS DEVICE\r\nCODE=10407\r\nDISPLAY="'+ '文档'.encode()+b'"\r\nONLINE=TRUE\r\n\x0c'
        self.data=(push if self.channel==0 and self.index==0 else b'')+self.replies[self.index]
        self.record('write',count=len(data));return WriteResult(len(data))
    def read(self,handle,size,timeout):
        if self.mode=='lost':self.possibly_inflight=True;raise KeyboardInterrupt('unobserved fake return')
        if self.mode=='zero':data=b''
        else:
            chunk=257 if self.channel==1 else 17
            data=self.data[:chunk];self.data=self.data[chunk:]
        self.record('read',data=data,count=len(data));return ReadResult(data)
    def close(self,handle,timeout):
        self.closed=True;self.record('close',result=-1 if self.mode=='release' else 0)
        if self.mode=='release':self.history[-1].native['release_rc']=-1
        return CloseResult(self.mode!='release')


class Runner(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.output=Path(self.temp.name)/'output';self.backends=[]
    def perform(self,mode='normal'):
        def factory(channel):
            backend=Fake(channel,mode if channel==0 else 'normal');self.backends.append(backend);return backend
        return run(self.output,factory,clock=lambda:0)
    def checked(self,result,wait):return verify(self.output,encoded(result),b'',wait,plan(),expected_ids=(os.getuid(),os.getgid()))

    def test_product_config_cli_reads_one_fixed_ews_path_and_retires_the_context(self):
        args = ['--library', str(self.output / 'unavailable.so'), '--library-sha256', '0' * 64,
                '--address', '4', '--output', str(self.output), '--product-config']
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(args), 0)
        selected = plan(product_config=True)
        self.assertEqual(json.loads(stdout.getvalue()), dict(result='management-plan-only', plan=selected,
                                                            native_library_loaded=False, device_opened=False))
        self.assertFalse(self.output.exists())
        with self.assertRaisesRegex(ValueError, 'at most one'):
            plan(product_config=True, product_status=True)
        fields = (b'<dd:MakeAndModel> HP LaserJet M1136 MFP </dd:MakeAndModel>'
                  b'<dd:SerialNumber>MOCK-0123</dd:SerialNumber><dd:ProductNumber>TEST-88</dd:ProductNumber>'
                  b'<dd:ServiceID>future-id</dd:ServiceID>')
        reply = self.product_config_response(fields)
        backend = Fake(1, queries=PRODUCT_CONFIG_QUERIES, replies=(reply,))
        def claim_ews(channel):
            self.assertEqual(channel, 1)
            return backend
        result = run(self.output, claim_ews, clock=lambda: 0, product_config=True)
        self.assertEqual(backend.writes, [PRODUCT_CONFIG_QUERIES[0][2]])
        self.assertEqual(backend.writes[0].splitlines()[0], b'GET /DevMgmt/ProductConfigDyn.xml HTTP/1.1')
        self.assertEqual(result['values'], {'PRODUCT_CONFIG': dict(http_status=200, make_and_model='HP LaserJet M1136 MFP',
                              serial_number='MOCK-0123', product_number='TEST-88', service_id='future-id')})
        self.assertTrue(result['usb_settled'])
        self.assertGreater(sum(entry.operation == 'read' for entry in backend.history), 1)
        self.assertEqual((self.output / 'PRODUCT_CONFIG.response').read_bytes(), reply)
        checked = verify(self.output, encoded(result), b'', 0, selected, expected_ids=(os.getuid(), os.getgid()))
        self.assertEqual(checked['classification'], 'management-normal')

    @staticmethod
    def product_config_response(fields):
        body = (b'<cfg:ProductConfigDyn xmlns:cfg="http://www.hp.com/schemas/imaging/con/ledm/productconfigdyn/2009/03/16" '
                b'xmlns:old="http://www.hp.com/schemas/imaging/con/ledm/productconfigdyn/2007/11/05" '
                b'xmlns:dd="http://www.hp.com/schemas/imaging/con/dictionaries/1.0/" xmlns:foreign="urn:test">'
                b'<cfg:ProductSettings><dd:SerialNumber>wrong-group</dd:SerialNumber></cfg:ProductSettings>'
                b'<old:ProductInformation><foreign:SerialNumber>wrong-namespace</foreign:SerialNumber>'
                + fields + b'</old:ProductInformation></cfg:ProductConfigDyn>')
        return (b'HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: ' + str(len(body)).encode()
                + b'\r\n\r\n' + body)

    def test_product_config_keeps_unknowns_and_http_or_xml_diagnostics(self):
        missing = dict(make_and_model=None, serial_number=None, product_number=None, service_id=None)
        response = self.product_config_response(b'<dd:SerialNumber/>')
        self.assertIsNone(product_config_reply(response[:-1]))
        self.assertEqual(product_config_reply(response), dict(http_status=200, **missing))
        not_found = b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n'
        self.assertEqual(product_config_reply(not_found), dict(http_status=404, **missing))
        duplicate = self.product_config_response(b'<dd:SerialNumber>a</dd:SerialNumber><dd:SerialNumber>b</dd:SerialNumber>')
        self.assertEqual(product_config_reply(duplicate), dict(http_status=200, **missing,
                         response_error='Invalid product configuration SerialNumber field'))
        wrong_root = self.product_config_response(b'').replace(b'cfg:ProductConfigDyn', b'cfg:ProductStatusDyn')
        self.assertEqual(product_config_reply(wrong_root), dict(http_status=200, **missing,
                         response_error='Not a ProductConfigDyn document'))

    @staticmethod
    def product_usage_response(fields):
        body = (b'<ProductUsageDyn xmlns="http://www.hp.com/schemas/imaging/con/ledm/productusagedyn/2007/12/11" '
                b'xmlns:dd="http://www.hp.com/schemas/imaging/con/dictionaries/1.0/" xmlns:other="urn:test">'
                b'<ScannerSubunit><dd:TotalImpressions>99</dd:TotalImpressions></ScannerSubunit>'
                b'<PrinterSubunit><other:TotalImpressions>98</other:TotalImpressions>'
                b'<Other><dd:TotalImpressions>97</dd:TotalImpressions></Other>'
                + fields + b'</PrinterSubunit></ProductUsageDyn>')
        return (b'HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: ' + str(len(body)).encode()
                + b'\r\n\r\n' + body)

    def test_product_usage_cli_one_fixed_ews_get_and_audited_receipt(self):
        args = ['--library', str(self.output / 'unavailable.so'), '--library-sha256', '0' * 64,
                '--address', '4', '--output', str(self.output), '--product-usage']
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(args), 0)
        selected = plan(product_usage=True)
        self.assertEqual(json.loads(stdout.getvalue()), dict(result='management-plan-only', plan=selected,
                                                            native_library_loaded=False, device_opened=False))
        self.assertFalse(self.output.exists())
        self.assertEqual(selected['queries'][0]['channel'], 1)
        with self.assertRaisesRegex(ValueError, 'at most one'):
            plan(product_config=True, product_usage=True)
        reply = self.product_usage_response(b'<dd:TotalImpressions> 005761 </dd:TotalImpressions>')
        backend = Fake(1, queries=PRODUCT_USAGE_QUERIES, replies=(reply,))
        result = run(self.output, lambda channel: backend, clock=lambda: 0, product_usage=True)
        self.assertEqual(backend.writes, [PRODUCT_USAGE_QUERIES[0][2]])
        self.assertEqual(backend.writes[0].splitlines()[0], b'GET /DevMgmt/ProductUsageDyn.xml HTTP/1.1')
        self.assertEqual(result['values'], {'PRODUCT_USAGE': dict(http_status=200, total_impressions=5761,
                                                                 total_impressions_raw='005761')})
        self.assertTrue(result['usb_settled'])
        self.assertEqual((self.output / 'PRODUCT_USAGE.response').read_bytes(), reply)
        checked = verify(self.output, encoded(result), b'', 0, selected, expected_ids=(os.getuid(), os.getgid()))
        self.assertEqual(checked['classification'], 'management-normal')

    def test_management_verifier_rejects_a_same_length_request_to_the_other_ews_path(self):
        config_request = PRODUCT_CONFIG_QUERIES[0][2]
        status_request = PRODUCT_STATUS_QUERIES[0][2]
        self.assertNotEqual(config_request, status_request)
        self.assertEqual(len(config_request), len(status_request))
        reply = self.product_config_response(b'<dd:MakeAndModel>Fixture</dd:MakeAndModel>')
        wrong = (('PRODUCT_CONFIG', 1, status_request),)
        backend = Fake(1, queries=wrong, replies=(reply,))
        with patch('driver_reimplementation.management_run.PRODUCT_CONFIG_QUERIES', wrong):
            result = run(self.output, lambda channel: backend, clock=lambda: 0, product_config=True)
        self.assertTrue(result['usb_settled'])
        with self.assertRaisesRegex(ValueError, 'fixed EWS request'):
            verify(self.output, encoded(result), b'', 0, plan(product_config=True),
                   expected_ids=(os.getuid(), os.getgid()))

    def test_product_usage_distinguishes_zero_missing_unknown_and_bad_responses(self):
        def read(field):
            return product_usage_reply(self.product_usage_response(field))
        self.assertIsNone(product_usage_reply(self.product_usage_response(b'')[:-1]))
        self.assertEqual(read(b''), dict(http_status=200, total_impressions=None, total_impressions_raw=None))
        for raw, numeric in ((b'0', 0), (b'', None), (b'unknown', None), (b'-1', None), (b'1.5', None)):
            with self.subTest(raw=raw):
                field = b'<dd:TotalImpressions>' + raw + b'</dd:TotalImpressions>'
                expected = dict(http_status=200, total_impressions=numeric, total_impressions_raw=raw.decode())
                self.assertEqual(read(field), expected)
        for fields in (b'<dd:TotalImpressions><Other>3</Other></dd:TotalImpressions>',
                       b'<dd:TotalImpressions>7</dd:TotalImpressions>' * 2):
            with self.subTest(fields=fields):
                self.assertEqual(read(fields), dict(http_status=200, total_impressions=None, total_impressions_raw=None,
                                                    response_error='Invalid or ambiguous printer TotalImpressions field'))
        not_found = b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n'
        self.assertEqual(product_usage_reply(not_found), dict(http_status=404, total_impressions=None,
                                                               total_impressions_raw=None))

    def test_printer_status_cli_plan_and_complete_single_print_exchange(self):
        args = ['--library', str(self.output / 'unavailable.so'), '--library-sha256', '0' * 64,
                '--address', '5', '--output', str(self.output), '--printer-status']
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(main(args), 0)
        expected = plan(printer_status=True)
        self.assertEqual(json.loads(stdout.getvalue()), dict(result='management-plan-only', plan=expected,
                                                            native_library_loaded=False, device_opened=False))
        self.assertFalse(self.output.exists())
        with self.assertRaises(ValueError):
            plan(printer_status=True, product_status=True)
        reply = b'@PJL INFO STATUS\r\nCODE=10023\r\nONLINE=TRUE\r\nDISPLAY="Printing"\r\n\x0c'
        backend = Fake(0, queries=PRINTER_STATUS_QUERIES, replies=(reply,))
        result = run(self.output, lambda channel: backend if channel == 0 else self.fail('Unexpected EWS channel'),
                     clock=lambda: 0, printer_status=True)
        self.assertEqual(backend.writes, [b'\x1b%-12345X@PJL INFO STATUS\r\n\x1b%-12345X'])
        self.assertTrue(result['usb_settled'])
        self.assertEqual(result['values']['STATUS'], dict(
            status_code=10023, online=True, display='"Printing"', reply_match='header-only', matching_replies=1,
            original_monitor_status=dict(mapped=True, severity=3, mask=1024),
            notifications=[dict(source='device', status_code=10407, online=True)]))
        self.assertTrue((self.output / 'STATUS.response').read_bytes().endswith(reply))
        self.assertEqual(verify(self.output, encoded(result), b'', 0, expected,
                                expected_ids=(os.getuid(), os.getgid()))['classification'], 'management-normal')

    def test_discovery_tree_preserves_resource_order_and_does_not_follow_uris(self):
        xml = (b'<ledm:DiscoveryTree xmlns:ledm="urn:ledm" xmlns:dd="urn:dictionary">'
               b'<dd:Version><dd:Revision>1</dd:Revision></dd:Version>'
               b'<ledm:SupportedTree><dd:ResourceURI>/DevMgmt/Example.xml</dd:ResourceURI>'
               b'<dd:ResourceType>ledm:Example</dd:ResourceType></ledm:SupportedTree>'
               b'<ledm:SupportedIfc><ledm:ManifestURI>https://printer.invalid/example</ledm:ManifestURI>'
               b'<dd:Revision>urn:example-revision</dd:Revision></ledm:SupportedIfc></ledm:DiscoveryTree>')
        reply = (b'HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: ' + str(len(xml)).encode()
                 + b'\r\n\r\n' + xml)
        backend = Fake(1, queries=DISCOVERY_TREE_QUERIES, replies=(reply,))
        result = run(self.output, lambda channel: backend, clock=lambda: 0, discovery_tree=True)
        resources = [dict(kind='tree', uri='/DevMgmt/Example.xml', type='ledm:Example', revision=None),
                     dict(kind='interface', uri='https://printer.invalid/example', type=None,
                          revision='urn:example-revision')]
        self.assertEqual(result['values']['DISCOVERY_TREE'], dict(http_status=200, resources=resources))
        self.assertEqual(backend.writes, [DISCOVERY_TREE_QUERIES[0][2]])
        self.assertEqual(backend.writes[0].split(b'\r\n', 1)[0], b'GET /DevMgmt/DiscoveryTree.xml HTTP/1.1')
        self.assertEqual((self.output / 'DISCOVERY_TREE.response').read_bytes(), reply)
        self.assertEqual(verify(self.output, encoded(result), b'', 0, plan(discovery_tree=True),
                                expected_ids=(os.getuid(), os.getgid()))['classification'], 'management-normal')

    def test_discovery_tree_distinguishes_http_error_empty_and_invalid_xml(self):
        not_found = b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n'
        self.assertEqual(discovery_tree_reply(not_found), dict(http_status=404, resources=None))
        for xml, expected_error in (
            (b'<DiscoveryTree/>', None),
            (b'<DiscoveryTree><SupportedIfc/></DiscoveryTree>', 'Discovery resource has no URI'),
            (b'<DiscoveryTree><SupportedTree><ResourceURI>/a</ResourceURI><ResourceURI>/b</ResourceURI>'
             b'</SupportedTree></DiscoveryTree>', 'Invalid discovery resource ResourceURI'),
        ):
            reply = (b'HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: ' + str(len(xml)).encode()
                     + b'\r\n\r\n' + xml)
            with self.subTest(xml=xml):
                self.assertIsNone(discovery_tree_reply(reply[:-1]))
                parsed = discovery_tree_reply(reply)
                self.assertEqual(parsed.get('response_error'), expected_error)
                self.assertEqual(parsed['resources'], None if expected_error else [])
        with self.assertRaises(ValueError):
            plan(product_status=True, discovery_tree=True)

    def test_scanner_status_uses_one_ews_request_and_retains_reported_values(self):
        body = (b'<s:ScannerStatus xmlns:s="http://www.hp.com/schemas/imaging/con/lel/scannerstatusdyn/2008/03/17">'
                b'<s:ScannerState>Idle</s:ScannerState><s:ScannerStateDescription>InputBinEmpty</s:ScannerStateDescription>'
                b'</s:ScannerStatus>')
        reply = b'HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: %d\r\n\r\n' % len(body) + body
        backend = Fake(1, queries=SCANNER_STATUS_QUERIES, replies=(reply,))
        result = run(self.output, lambda channel: backend if channel == 1 else self.fail('Unexpected USB channel'),
                     clock=lambda: 0, scanner_status=True)
        self.assertEqual(result['values'], {'SCANNER_STATUS': {'http_status': 200, 'scanner_state': 'Idle',
                                                                'scanner_state_description': 'InputBinEmpty'}})
        self.assertEqual([request.splitlines()[0] for request in backend.writes],
                         [b'GET /DevMgmt/ScannerStatusDyn.xml HTTP/1.1'])
        self.assertEqual(verify(self.output, encoded(result), b'', 0, plan(scanner_status=True),
                                expected_ids=(os.getuid(), os.getgid()))['classification'], 'management-normal')

    def test_scanner_status_distinguishes_missing_and_conflicting_values(self):
        not_found = b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n'
        self.assertEqual(scanner_status_reply(not_found),
                         dict(http_status=404, scanner_state=None, scanner_state_description=None))
        for body, error in ((b'<ScannerStatus/>', None),
                            (b'<ScannerStatus><ScannerState>Idle</ScannerState><ScannerState>Busy</ScannerState>'
                             b'</ScannerStatus>', 'Invalid ScannerState field')):
            reply = b'HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: %d\r\n\r\n' % len(body) + body
            with self.subTest(body=body):
                self.assertIsNone(scanner_status_reply(reply[:-1]))
                parsed = scanner_status_reply(reply)
                self.assertEqual(parsed.get('response_error'), error)
                self.assertIsNone(parsed['scanner_state'])
        with self.assertRaises(ValueError):
            plan(scanner_status=True, discovery_tree=True)

    def test_five_queries_split_replies_and_two_locally_closed_contexts(self):
        result=self.perform();self.assertEqual(result['queries_completed'],5)
        self.assertEqual(result['values']['PAGECOUNT'],dict(value=5740))
        self.assertEqual(result['values']['CONSUMABLES']['consumables'][0]['percentage_remaining'],60)
        self.assertEqual([len(b.writes) for b in self.backends],[4,1])
        self.assertEqual(self.checked(result,0)['classification'],'management-normal')
    def test_short_out_stops_without_resend_but_known_close_is_checkable(self):
        result=self.perform('short');self.assertEqual(result['queries_completed'],0)
        self.assertFalse(result['usb_settled'])
        self.assertEqual([len(b.writes) for b in self.backends],[1])
        self.assertEqual(self.checked(result,2)['classification'],'management-incomplete-locally-closed')
    def test_zero_reads_are_bounded_and_never_become_success(self):
        result=self.perform('zero');self.assertEqual(result['queries_completed'],0)
        self.assertFalse(result['usb_settled'])
        self.assertEqual(len([e for e in self.backends[0].history if e.operation=='read']),32)
        self.checked(result,2)
    def test_lost_return_and_release_error_cannot_pass_restore_check(self):
        for mode in ('lost','release','open-release'):
            with self.subTest(mode=mode):
                self.output=Path(self.temp.name)/mode;self.backends=[];result=self.perform(mode)
                self.assertEqual(result['result'],'management-incomplete')
                self.assertFalse(result['usb_settled'])
                with self.assertRaises(ValueError):self.checked(result,2)
                if mode=='lost':self.assertFalse(self.backends[0].closed)

    def test_stopping_between_complete_replies_settles_the_lease(self):
        backend = Fake(0)
        result = run(self.output, lambda channel: backend, clock=lambda: 0,
                     stop=lambda: bool(backend.writes) and not backend.data)
        self.assertEqual(result['result'], 'management-incomplete')
        self.assertTrue(result['usb_settled'])
        self.assertTrue(backend.closed)
        self.assertEqual(len(backend.writes), 1)

    def test_each_management_query_refreshes_the_recovery_marker(self):
        backends = {channel: Fake(channel) for channel in (0, 1)}
        writes_before_refresh = []
        result = run(self.output, backends.__getitem__, clock=lambda: 0,
                     begin=lambda: writes_before_refresh.append(sum(len(b.writes) for b in backends.values())))
        self.assertTrue(result['usb_settled'])
        self.assertEqual(writes_before_refresh, [0, 1, 2, 3, 4])

    def test_cli_preserves_lease_only_for_uncertain_usb_operations(self):
        library = Path(self.temp.name) / 'mock.so'
        library.touch()
        for mode, settled in (('existing-output', False), ('open-refused', True),
                              ('open-release', False), ('short', False)):
            with self.subTest(mode=mode):
                output = Path(self.temp.name) / mode
                if mode == 'existing-output':
                    output.mkdir()
                args = ['--library', str(library), '--library-sha256', '0' * 64, '--address', '5',
                        '--output', str(output), '--execute']
                backend = Fake(0, mode)
                with (patch('tools.management_once.usb_lease') as lock,
                      patch('tools.management_once.require_paused'), patch('tools.management_once.resource.setrlimit'),
                      patch('tools.management_once.os.umask'), patch('driver_reimplementation.device_linux.DeviceLibrary'),
                      patch('driver_reimplementation.device_linux.DeviceBackend', return_value=backend) as factory,
                      redirect_stdout(io.StringIO())):
                    lease = lock.return_value.__enter__.return_value
                    if mode == 'existing-output':
                        with self.assertRaises(FileExistsError):
                            main(args)
                        lease.begin.assert_not_called()
                        factory.assert_not_called()
                    else:
                        self.assertEqual(main(args), 2)
                        lease.begin.assert_called_once_with('management')
                    self.assertEqual(lease.settle.call_count, int(settled))
    def test_changed_artifact_or_wrong_wait_does_not_pass(self):
        result=self.perform()
        with self.assertRaises(ValueError):self.checked(result,2)
        (self.output/'PAGECOUNT.response').write_bytes(b'changed')
        with self.assertRaises(ValueError):self.checked(result,0)

    def test_product_status_reads_one_endpoint_and_preserves_reported_categories(self):
        body = (b'<p:ProductStatusDyn xmlns:p="urn:product" xmlns:d="urn:status">'
                b'<p:Status><d:StatusCategory>ready</d:StatusCategory></p:Status>'
                b'<p:Status><d:StatusCategory>unknownFutureValue</d:StatusCategory></p:Status>'
                b'</p:ProductStatusDyn>')
        reply = b'HTTP/1.1 200 OK\r\nContent-Type: application/xml\r\nContent-Length: %d\r\n\r\n' % len(body) + body
        backend = Fake(1,queries=PRODUCT_STATUS_QUERIES,replies=(reply,))
        result = run(self.output,lambda channel: backend if channel==1 else self.fail('Unexpected PRINT channel'),
                     clock=lambda:0,product_status=True)
        self.assertEqual(result['values'],{'PRODUCT_STATUS':dict(http_status=200,
            status_categories=['ready','unknownFutureValue'])})
        self.assertEqual(result['queries_completed'],1)
        self.assertEqual(len(backend.writes),1)
        self.assertEqual(backend.writes[0].splitlines()[0],b'GET /DevMgmt/ProductStatusDyn.xml HTTP/1.1')
        proof = verify(self.output,encoded(result),b'',0,plan(product_status=True),
                       expected_ids=(os.getuid(),os.getgid()))
        self.assertEqual(proof['classification'],'management-normal')

    def test_product_status_records_http_failure_without_another_request(self):
        reply = b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n'
        backend = Fake(1,queries=PRODUCT_STATUS_QUERIES,replies=(reply,))
        result = run(self.output,lambda channel:backend,clock=lambda:0,product_status=True)
        self.assertEqual(len(backend.writes),1)
        self.assertTrue(backend.closed)
        self.assertEqual(result['result'],'management-complete-and-closed')
        self.assertEqual(result['values']['PRODUCT_STATUS'],dict(http_status=404,status_categories=None))

    def test_product_status_rejects_xml_declarations_and_does_not_infer_ready(self):
        body = b'<!DOCTYPE ProductStatusDyn><ProductStatusDyn/>'
        reply = b'HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: %d\r\n\r\n' % len(body) + body
        self.assertIsNone(product_status_reply(reply[:-1]))
        self.assertEqual(product_status_reply(reply),dict(http_status=200,status_categories=None,
            response_error='DTD and entity declarations are not permitted'))

    def test_media_handling_preserves_reported_values_from_chunked_http(self):
        body = (b'<m:MediaHandlingDyn xmlns:m="urn:media" xmlns:d="urn:status">'
                b'<m:InputTray><d:InputBin>Tray1</d:InputBin></m:InputTray>'
                b'<m:InputTray><d:InputBin>futureTray</d:InputBin></m:InputTray>'
                b'<m:Accessories><d:MediaHandlingDeviceFunctionType>futureAccessory'
                b'</d:MediaHandlingDeviceFunctionType></m:Accessories></m:MediaHandlingDyn>')
        reply = (b'HTTP/1.1 200 OK\r\nContent-Type: application/xml\r\nTransfer-Encoding: chunked\r\n\r\n'
                 + b''.join(b'%x\r\n' % len(part) + part + b'\r\n' for part in (body[:155], body[155:]))
                 + b'0\r\n\r\n')
        backend = Fake(1,queries=MEDIA_HANDLING_QUERIES,replies=(reply,))
        result = run(self.output,lambda channel: backend if channel==1 else self.fail('Unexpected PRINT channel'),
                     clock=lambda:0,media_handling=True)
        self.assertEqual(result['values'],{'MEDIA_HANDLING':dict(http_status=200,
            input_trays=['Tray1','futureTray'],accessories=['futureAccessory'])})
        self.assertEqual([request.splitlines()[0] for request in backend.writes],
                         [b'GET /DevMgmt/MediaHandlingDyn.xml HTTP/1.1'])
        proof = verify(self.output,encoded(result),b'',0,plan(media_handling=True),
                       expected_ids=(os.getuid(),os.getgid()))
        self.assertEqual(proof['classification'],'management-normal')

    def test_media_handling_does_not_infer_capabilities_from_failed_or_empty_response(self):
        not_found = b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n'
        empty = b'<MediaHandlingDyn/>'
        reply = b'HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: %d\r\n\r\n' % len(empty) + empty
        self.assertEqual(media_handling_reply(not_found),dict(http_status=404,input_trays=None,accessories=None))
        self.assertEqual(media_handling_reply(reply),dict(http_status=200,input_trays=[],accessories=[]))
        with self.assertRaises(ValueError):
            plan(product_status=True, media_handling=True)

    def test_media_details_cli_and_verified_fixed_exchange(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(['--library', 'missing.so', '--library-sha256', '0' * 64,
                                   '--address', '5', '--output', str(self.output), '--media-details']), 0)
        self.assertEqual(json.loads(out.getvalue())['plan'], plan(media_details=True))
        self.assertFalse(self.output.exists())
        xml = (MEDIA_PREFIX + b'<m:MediaHandlingInfo><d:DefaultInputTray>Tray1</d:DefaultInputTray>'
               b'</m:MediaHandlingInfo><m:InputTray><d:InputBin>Tray1</d:InputBin>'
               b'<d:MediaType>plain</d:MediaType></m:InputTray>' + MEDIA_SUFFIX)
        reply = b'HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: %d\r\n\r\n' % len(xml) + xml
        backend = Fake(1, queries=MEDIA_DETAILS_QUERIES, replies=(reply,))
        result = run(self.output, lambda channel: backend, clock=lambda: 0, media_details=True)
        self.assertEqual(backend.writes, [MEDIA_HANDLING_QUERIES[0][2]])
        self.assertEqual(result['values']['MEDIA_DETAILS'], dict(http_status=200, default_input_tray='Tray1',
                         default_output_bin=None, input_tray_media=[dict(input_bin='Tray1', media_type='plain',
                                                                         media_size_name=None)]))
        self.assertEqual(verify(self.output, encoded(result), b'', 0, plan(media_details=True),
                                expected_ids=(os.getuid(),os.getgid()))['classification'], 'management-normal')


if __name__=='__main__':unittest.main()
