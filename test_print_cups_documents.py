"""Offline exact ZJS documents and copy ordering for an owned CUPS job."""
from dataclasses import replace
from pathlib import Path
import unittest
from unittest.mock import Mock

from driver_reimplementation import print_zjs as zjs
from driver_reimplementation.print_cups_documents import COLLATED, UNCOLLATED, compose_rendered_documents
from driver_reimplementation.print_cups_usb import check_job
from driver_reimplementation.print_job import PROLOGUE


FIXTURE = (Path(__file__).resolve().parent / 'analysis/reimplementation/print-cups-usb/job.bin').read_bytes()
CHUNKS = zjs.decode_stream(FIXTURE[len(PROLOGUE):])
A, B, C = (CHUNKS[start:start + 5] for start in (1, 6, 11))


def document(*pages):
    records = (CHUNKS[0], *(item for page in pages for item in page), CHUNKS[-1])
    return PROLOGUE + zjs.encode_stream(records)


def device_copy(page, copies):
    header, *rest = page
    items = tuple(replace(item, value=copies) if item.identifier == 4 else item for item in header.items)
    return (replace(header, items=items), *rest)


def compose(data, *, count=2, copies=1, handling=COLLATED, validate=check_job):
    return compose_rendered_documents(data, document_count=count, copies=copies, handling=handling,
                                      validate_document=validate)


class CupsDocuments(unittest.TestCase):
    def test_validated_source_order_and_one_document_legacy_bytes(self):
        first, second = document(A, B), document(C)
        validator = Mock(wraps=check_job)
        for handling in (COLLATED, UNCOLLATED):
            with self.subTest(handling=handling):
                self.assertEqual(compose(first + second, handling=handling, validate=validator), document(A, B, C))
                self.assertEqual([entry.args for entry in validator.call_args_list], [(first,), (second,)])
                validator.reset_mock()
        old = document(device_copy(A, 2))
        self.assertIs(compose(old, count=1), old)
        with self.assertRaises(ValueError):
            check_job(first + second)

    def test_global_collation_reorders_complete_sets_from_different_document_sizes(self):
        emitted = document(*([A, B] * 3)) + document(*([C] * 3))
        actual = compose(emitted, copies=3)
        self.assertEqual(actual, document(*([A, B, C] * 3)))
        check_job(actual)

    def test_uncollated_keeps_both_supported_copy_representations_bytewise(self):
        emitted = document(A, A, B, B) + document(C, C)
        self.assertEqual(compose(emitted, copies=2, handling=UNCOLLATED), document(A, A, B, B, C, C))
        a, b, c = (device_copy(page, 3) for page in (A, B, C))
        self.assertEqual(compose(document(a, b) + document(c), copies=3, handling=UNCOLLATED), document(a, b, c))
        for data, copies, handling in (
                (document(a, b) + document(c), 3, COLLATED),
                (document(A, A, A) + document(c), 3, UNCOLLATED),
                (document(a, b) + document(c), 2, UNCOLLATED),
                (document(a, b) + document(c), 1, UNCOLLATED)):
            with self.subTest(copies=copies, handling=handling), self.assertRaisesRegex(ValueError, 'device copy'):
                compose(data, copies=copies, handling=handling)

    def test_copy_count_and_repetitions_fail_closed(self):
        for pages, reason, handling in (
                ((A, B, A), 'page count', COLLATED),
                ((A, B, A, C), 'page repetitions', COLLATED),
                ((A, B, A, B), 'page repetitions', UNCOLLATED)):
            with self.subTest(pages=len(pages), reason=reason, handling=handling), self.assertRaisesRegex(ValueError, reason):
                compose(document(*pages) + document(C, C), copies=2, handling=handling)

    def test_original_scheduler_count_blocks_a_surviving_subset_or_extra_document(self):
        validator = Mock(wraps=check_job)
        for data, count in ((document(B), 2), (document(A) + document(B), 1),
                            (document(A) + document(B) + document(C), 2)):
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, 'document count'):
                compose(data, count=count, validate=validator)
        validator.assert_not_called()

    def test_declared_lengths_ignore_prologue_bytes_inside_an_opaque_jbig_body(self):
        # This synthetic body exercises transport framing only. The existing
        # validator treats compressed bytes as opaque except for their bounds.
        head, bih, symbol, end_bih, end_page = A
        body = PROLOGUE + zjs.MAGIC + zjs.Chunk(zjs.END_DOC, (), b'').to_wire() + symbol.data.rstrip(b'\0')
        buried = (head, bih, replace(symbol, data=body + b'\0' * (-len(body) % 16)), end_bih, end_page)
        first, second = document(buried), document(B)
        self.assertEqual(compose(first + second), document(buried, B))

    def test_damaged_framing_never_passes_standalone_validation(self):
        first, second = document(A), document(B)
        for bad in (second[:-1], second.replace(zjs.MAGIC, b'bad!', 1),
                    second[:len(PROLOGUE) + 4] + b'\xff' * zjs.HEADER.size + second[len(PROLOGUE) + 20:],
                    second + b'trailing'):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                compose(first + bad)
        head, bih, body, end_jbig, end_page = A
        bad_bih = replace(bih, data=b'\0' * len(bih.data))
        with self.assertRaisesRegex(ValueError, 'JBIG header'):
            compose(document((head, bad_bih, body, end_jbig, end_page)) + second)

    def test_stream_and_global_chunk_budgets_not_per_document(self):
        with self.assertRaisesRegex(ValueError, 'immutable bytes'):
            compose(bytes(zjs.MAX_STREAM + 1))
        # Each fragment is below both bounds by itself, yet their complete
        # aggregate exceeds the backend's chunk budget.
        individual = document(*([A] * 410))
        check_job(individual)
        with self.assertRaisesRegex(ValueError, 'chunk budget'):
            compose(individual * 2)
        near_budget = document(*([A] * 409))
        combined = compose(near_budget * 2)
        self.assertEqual(combined, document(*([A] * 818)))
        check_job(combined)
