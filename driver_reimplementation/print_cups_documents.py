# SPDX-License-Identifier: GPL-2.0-or-later
"""Compose complete rendered CUPS documents without changing their page records."""
from dataclasses import dataclass

from . import print_zjs as zjs
from .print_job import PROLOGUE


COLLATED = 'separate-documents-collated-copies'
UNCOLLATED = 'separate-documents-uncollated-copies'
_PREFIX = PROLOGUE + zjs.MAGIC
_HEADER_BYTES = zjs.HEADER.size
_MIN_DOCUMENT_CHUNKS = 7  # Document start/end and one complete page.


@dataclass(frozen=True)
class _Page:
    wire: memoryview
    copies: int


@dataclass(frozen=True)
class _Document:
    wire: memoryview
    header: memoryview
    pages: tuple[_Page, ...]
    footer: memoryview


def _split(job):
    """Read framing by declared chunk lengths, never by payload patterns."""
    view = memoryview(job)
    count = 0

    def chunk(offset):
        nonlocal count
        if count >= zjs.MAX_CHUNKS or len(job) - offset < _HEADER_BYTES:
            raise ValueError('CUPS document chunk budget or incomplete header')
        size, kind, _, _, signature = zjs.HEADER.unpack_from(job, offset)
        if (not _HEADER_BYTES <= size <= zjs.MAX_CHUNK or size > len(job) - offset or
                not zjs.START_DOC <= kind <= zjs.END_JBIG or signature != 0x5a5a):
            raise ValueError('Invalid CUPS document chunk framing')
        count += 1
        return kind, offset + size

    offset = 0
    while offset < len(job):
        start = offset
        if not job.startswith(_PREFIX, start):
            raise ValueError('Expected fixed CUPS document prologue at its boundary')
        kind, offset = chunk(start + len(_PREFIX))
        if kind != zjs.START_DOC:
            raise ValueError('Expected CUPS start-document chunk')
        head = offset
        pages = []
        page_start = None
        while True:
            position = offset
            kind, offset = chunk(position)
            if kind == zjs.END_DOC:
                if page_start is not None or not pages:
                    raise ValueError('Incomplete or empty CUPS document')
                yield _Document(view[start:offset], view[start:head], tuple(pages), view[position:offset])
                break
            if kind == zjs.START_PAGE and page_start is None:
                page_start = position
                header = zjs.decode_chunk(job[position:offset])
                copies = [item.value for item in header.items if item.identifier == 4]
                if len(copies) != 1:
                    raise ValueError('Expected one CUPS page copy field')
                device_copies = copies[0]
            elif kind == zjs.END_PAGE and page_start is not None:
                pages.append(_Page(view[page_start:offset], device_copies))
                page_start = None
            elif kind not in (zjs.JBIG_BIH, zjs.JBIG_HID, zjs.END_JBIG) or page_start is None:
                raise ValueError('Unexpected CUPS page boundary')


def _repeated(pages, sets, *, collated):
    """Recover one logical set only from a complete byte-identical repetition."""
    if len(pages) % sets:
        raise ValueError('CUPS page count is inconsistent with the requested copies')
    if collated:
        length = len(pages) // sets
        logical = pages[:length]
        repeats = (logical[i % length] for i in range(len(pages)))
    else:
        logical = pages[::sets]
        repeats = (logical[i // sets] for i in range(len(pages)))
    if any(actual.wire != expected.wire for actual, expected in zip(pages, repeats)):
        raise ValueError('CUPS page repetitions do not match the requested copy handling')
    return logical


def compose_rendered_documents(job, *, document_count, copies, handling, validate_document):
    """Return one bounded ZJS job with the trusted scheduler's document/copy order.

    The callback raises on invalid standalone documents. A single valid
    document is returned unchanged. The helper applies only to rendered
    documents; the raw backend still uses its standalone validator.
    """
    zjs.immutable(job, zjs.MAX_STREAM)
    zjs.integer(document_count, 1, zjs.MAX_CHUNKS // _MIN_DOCUMENT_CHUNKS)
    zjs.integer(copies, 1, 999)
    if handling not in (COLLATED, UNCOLLATED):
        raise ValueError('Separate-document copy handling required')
    documents = tuple(_split(job))
    if len(documents) != document_count:
        raise ValueError('Rendered document count does not match the CUPS job')
    for document in documents:
        validate_document(bytes(document.wire))
    if document_count == 1:
        return job

    device_copies = {page.copies for document in documents for page in document.pages}
    collated = handling == COLLATED
    if device_copies != {1} and (collated or device_copies != {copies}):
        raise ValueError('CUPS device copy fields do not match the requested copy handling')
    if copies == 1 or device_copies == {copies}:
        ordered = [page.wire for document in documents for page in document.pages]
    else:
        sets = [_repeated(document.pages, copies, collated=collated) for document in documents]
        if collated:
            ordered = [page.wire for _ in range(copies) for logical in sets for page in logical]
        else:
            ordered = [page.wire for document in documents for page in document.pages]
    # Reuse precisely the original records. Combining documents removes
    # framing bytes and never increases the input byte or chunk count.
    return b''.join((documents[0].header, *ordered, documents[-1].footer))
