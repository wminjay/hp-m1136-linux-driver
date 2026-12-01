"""Active scheduler identity and copy semantics for private CUPS jobs."""
from pathlib import Path
import unittest
from unittest.mock import patch

from driver_reimplementation import print_cups_job_ticket as ticket, print_maintenance_ipp as ipp


class JobTicketTests(unittest.TestCase):
    def response(self, query, group, shape, fields):
        op = (ipp._attr(ipp.CHARSET, b'attributes-charset', b'utf-8') +
              ipp._attr(ipp.LANG, b'attributes-natural-language', b'en'))
        attrs = b''.join(ipp._attr(shape[name], name, value.to_bytes(4, 'big') if isinstance(value, int) else value)
                         for name, value in fields.items())
        request_id = ipp.HEAD.unpack_from(query.body)[3]
        body = ipp.HEAD.pack(2, 0, 0, request_id) + bytes((ipp.OP,)) + op
        if fields:
            body += bytes((group,)) + attrs
        body += bytes((ipp.END,))
        return ipp.Exchange(query, 200, 'application/ipp', body)

    def read(self, argv_copies='2', *, published_default=True, **change):
        fields = {b'job-id': 7, b'job-printer-uri': b'ipp://lan.local:8631/printers/Lab', b'job-state': 5,
                  b'number-of-documents': 2, b'copies': 2,
                  b'multiple-document-handling': b'separate-documents-collated-copies'}
        for name, value in change.items():
            key = name.replace('_', '-').encode('ascii')
            if value is None:
                del fields[key]
            else:
                fields[key] = value

        def exchange(path, query):
            self.assertEqual(path, Path('/run/lab/cups.sock'))
            self.assertEqual(query.resource, '/printers/Lab')
            opcode = ipp.HEAD.unpack_from(query.body)[2]
            if opcode == 0x0009:
                return self.response(query, ipp.JOB, ticket._JOB_FIELDS, fields)
            self.assertEqual(opcode, 0x000b)
            default = ticket._HANDLING_DEFAULT
            return self.response(query, ipp.PRINTER, {default: ipp.KEYWORD},
                                 {default: b'separate-documents-collated-copies'} if published_default else {})

        with patch.object(ticket, '_exchange', side_effect=exchange) as request:
            result = ticket.read_job_ticket(Path('/run/lab/cups.sock'), 'Lab', '7', argv_copies)
            return result, request.call_count

    def test_explicit_ticket_matches_active_job(self):
        self.assertEqual(self.read(), (ticket.JobTicket(2, 2, 'separate-documents-collated-copies'), 1))

    def test_omitted_handling_resolves_private_queue_default_only_when_needed(self):
        self.assertEqual(self.read(multiple_document_handling=None),
                         (ticket.JobTicket(2, 2, 'separate-documents-collated-copies'), 2))
        self.assertEqual(self.read(multiple_document_handling=None, published_default=False),
                         (ticket.JobTicket(2, 2, 'separate-documents-uncollated-copies'), 2))
        self.assertEqual(self.read('1', number_of_documents=1, copies=None, multiple_document_handling=None),
                         (ticket.JobTicket(1, 1, 'separate-documents-uncollated-copies'), 1))

    def test_refuses_missing_count_wrong_job_and_nonprocessing_state(self):
        for inconsistent in (dict(number_of_documents=None), dict(number_of_documents=0), dict(job_id=8),
                             dict(job_state=7), dict(copies=1), dict(job_printer_uri=b'ipp://localhost/printers/Other')):
            with self.subTest(inconsistent=inconsistent), self.assertRaises(ValueError):
                self.read(**inconsistent)
