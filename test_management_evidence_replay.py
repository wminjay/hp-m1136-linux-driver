"""Independent management replay rejects fully resealed request and value changes."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from driver_reimplementation import management_run as runner
from driver_reimplementation.scanner_capture_files import encoded
import test_management_run as model
from tools.management_verify import verify


def http(body):
    return b'HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\nContent-Length: %d\r\n\r\n' % len(body) + body


ENDPOINTS = {
    'printer_status': (runner.PRINTER_STATUS_QUERIES, (model.REPLIES[2],)),
    'media_handling': (runner.MEDIA_HANDLING_QUERIES, (
        http(b'<MediaHandlingDyn><InputTray><InputBin>Tray1</InputBin></InputTray></MediaHandlingDyn>'),)),
    'discovery_tree': (runner.DISCOVERY_TREE_QUERIES, (
        http(b'<DiscoveryTree><SupportedTree><ResourceURI>/DevMgmt/Example.xml</ResourceURI>'
             b'</SupportedTree></DiscoveryTree>'),)),
    'scanner_status': (runner.SCANNER_STATUS_QUERIES, (
        http(b'<ScannerStatus><ScannerState>Idle</ScannerState></ScannerStatus>'),)),
}


class ManagementEvidenceReplay(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)
        self.ids = (os.geteuid(), os.getegid())

    def capture(self, name, *, endpoint=None, replies=None, mode='normal'):
        output = self.parent / name
        queries, expected = ENDPOINTS[endpoint] if endpoint else (runner.QUERIES, model.REPLIES)
        options = {endpoint: True} if endpoint else {}
        result = runner.run(output, lambda channel: model.Fake(channel, mode, queries=queries,
                            replies=expected if replies is None else replies), clock=lambda: 0, **options)
        return output, result, runner.plan(**options)

    def check(self, output, receipt, plan, wait):
        return verify(output, encoded(receipt), b'', wait, plan, expected_ids=self.ids)

    @staticmethod
    def reseal(output, receipt):
        manifest_path = output / 'manifest.json'
        manifest = json.loads(manifest_path.read_bytes())
        for name in manifest['files']:
            raw = (output / name).read_bytes()
            manifest['files'][name] = dict(bytes=len(raw), sha256=sha256(raw).hexdigest())
        raw = encoded(manifest)
        manifest_path.write_bytes(raw)
        return dict(receipt, manifest_sha256=sha256(raw).hexdigest())

    def forge_value(self, output, receipt, name, value, *, forge_event=True):
        forged = deepcopy(receipt)
        del forged['manifest_sha256']
        forged['values'][name] = value
        (output / 'result.json').write_bytes(encoded(forged))
        journal = output / 'events.jsonl'
        events = [json.loads(line) for line in journal.read_bytes().splitlines()]
        if forge_event:
            event, = (row for row in events if row['event'] == 'query-complete' and row['name'] == name)
            event['value'] = value
        events[-1]['result'] = forged
        journal.write_bytes(b''.join(encoded(row) for row in events))
        return self.reseal(output, forged)

    def test_all_fixed_non_product_requests_are_bound_beyond_their_length(self):
        cases = ((None, 'PAGECOUNT'), (None, 'CONSUMABLES'),
                 *((endpoint, queries[0][0]) for endpoint, (queries, _) in ENDPOINTS.items()))
        for endpoint, query in cases:
            with self.subTest(endpoint=endpoint, query=query):
                output, receipt, plan = self.capture(query, endpoint=endpoint)
                self.assertEqual(self.check(output, receipt, plan, 0)['classification'], 'management-normal')
                request = output / (query + '.request')
                before = request.read_bytes()
                # Change the EWS path or PJL query while preserving every
                # sealed size and native OUT count.
                token = query.encode('ascii')
                replacement = before.replace(b'/DevMgmt/', b'/DeVMgmt/', 1) if before.startswith(b'GET ') else (
                    before.replace(token, token[:-1] + b'X', 1))
                self.assertEqual(len(replacement), len(before))
                self.assertNotEqual(replacement, before)
                request.write_bytes(replacement)
                with self.assertRaisesRegex(ValueError, 'fixed (EWS|PJL) request'):
                    self.check(output, self.reseal(output, receipt), plan, 0)

    def test_reported_value_and_matching_event_do_not_override_raw_replies(self):
        for label, endpoint, query, changed, forge_event in (
                ('default', None, 'PAGECOUNT', {'value': 1111}, True),
                ('child-only', None, 'PAGECOUNT', {'value': 1111}, False),
                ('pjl-detail', 'printer_status', 'STATUS',
                 {'original_monitor_status': dict(mapped=True, severity=1, mask=9)}, True),
                ('ews', 'scanner_status', 'SCANNER_STATUS', {'scanner_state': 'Busy'}, True)):
            with self.subTest(case=label):
                output, receipt, plan = self.capture(label, endpoint=endpoint)
                self.assertEqual(self.check(output, receipt, plan, 0)['classification'], 'management-normal')
                before = (output / (query + '.response')).read_bytes()
                value = dict(receipt['values'][query], **changed)
                self.assertNotEqual(value, receipt['values'][query])
                forged = self.forge_value(output, receipt, query, value, forge_event=forge_event)
                self.assertEqual((output / (query + '.response')).read_bytes(), before)
                with self.assertRaisesRegex(ValueError, 'does not match raw response|do not match verified raw responses'):
                    self.check(output, forged, plan, 0)

    def test_incomplete_second_reply_preserves_only_a_verified_prefix(self):
        replies = (model.REPLIES[0], model.REPLIES[1][:-1], *model.REPLIES[2:])
        output, receipt, plan = self.capture('partial', replies=replies)
        self.assertEqual(receipt['values'], {'POWERSAVETIME': {'value': 15}})
        self.assertEqual((output / 'INACTIVEOFFTIME.response').read_bytes(), replies[1])
        proof = self.check(output, receipt, plan, 2)
        self.assertEqual((proof['classification'], proof['queries_completed']),
                         ('management-incomplete-locally-closed', 1))
        forged = self.forge_value(output, receipt, 'POWERSAVETIME', {'value': 16})
        with self.assertRaisesRegex(ValueError, 'query value does not match raw response'):
            self.check(output, forged, plan, 2)

    def test_partial_out_still_requires_the_exact_request_bytes(self):
        output, receipt, plan = self.capture('short-out', mode='short')
        self.assertEqual(self.check(output, receipt, plan, 2)['queries_completed'], 0)
        path = output / 'POWERSAVETIME.request'
        request = path.read_bytes()
        changed = request.replace(b'POWERSAVETIME', b'POWERSAVETIMX')
        self.assertEqual(len(changed), len(request))
        self.assertNotEqual(changed, request)
        path.write_bytes(changed)
        with self.assertRaisesRegex(ValueError, 'fixed PJL request'):
            self.check(output, self.reseal(output, receipt), plan, 2)
