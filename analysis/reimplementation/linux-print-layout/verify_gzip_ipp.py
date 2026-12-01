# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay normal compressed PDF requests through a private CUPS ServerBin."""

import gzip
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import time

from verify import A4, URI, pdf, verify
from raw_ipp import send_gzip


FILTER = Path("serverbin/filter/gziptoany")
CAPTURE = Path("capture")
SCHEDULER_LOG = Path("scheduler.log")


def request(operation, attributes, *, filename=None):
    command = Path("gzip.test")
    document = f"FILE {filename}\n" if filename else ""
    command.write_text(
        f"""{{
OPERATION {operation}
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR name requesting-user-name root
{attributes}
{document}STATUS successful-ok
}}
""",
        encoding="ascii",
    )
    result = subprocess.run(
        ("ipptool", "-tv", URI, str(command)),
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    return result.stdout


def field(response, name, kind):
    values = re.findall(rf"^\s+{name} \({kind}\) = (.+)$", response, re.M)
    assert len(values) == 1, response
    return values[0]


def submit(operation, name, *, compressed):
    ticket = "GROUP job-attributes-tag\nATTR keyword media iso_a4_210x297mm"
    document = "ATTR mimetype document-format application/pdf"
    if compressed:
        data = Path("marks.pdf.gz").read_bytes()
    if operation == "Print-Job":
        if compressed:
            return int(send_gzip(URI, data, name=name))
        response = request(
            operation,
            f"ATTR name job-name {name}\n{document}\n{ticket}",
            filename="marks.pdf",
        )
        return int(field(response, "job-id", "integer"))

    assert operation == "Send-Document"
    response = request("Create-Job", f"ATTR name job-name {name}\n{ticket}")
    job = int(field(response, "job-id", "integer"))
    if compressed:
        send_gzip(URI, data, job=job)
    else:
        request(operation, f"ATTR integer job-id {job}\nATTR boolean last-document true\n{document}",
                filename="marks.pdf")
    return job


def settle(job):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        result = request(
            "Get-Job-Attributes",
            f"ATTR integer job-id {job}\nATTR keyword requested-attributes job-state",
        )
        state = field(result, "job-state", "enum")
        if state in {"completed", "aborted", "canceled", "processing-stopped"}:
            log = SCHEDULER_LOG.read_text()
            return state, "\n".join(
                line for line in log.splitlines() if f"[Job {job}]" in line
            )
        time.sleep(0.1)
    raise AssertionError(f"Job {job} did not reach a terminal state")


def output(job):
    return (CAPTURE / f"{job}.ras").read_bytes(), (CAPTURE / f"{job}.zjs").read_bytes()


def main():
    assert not Path("/dev/bus/usb").exists()
    backend = request(
        "Get-Printer-Attributes",
        "ATTR keyword requested-attributes compression-supported",
    )
    assert "gzip" in field(backend, "compression-supported", "1setOf keyword").split(",")

    pdf("marks.pdf", [(*A4, ((70, 700, 18, 18), (430, 145, 55, 25)))])
    encoded = gzip.compress(Path("marks.pdf").read_bytes(), mtime=0)
    Path("marks.pdf.gz").write_bytes(encoded)
    FILTER.unlink()  # The old Debian ServerBin omitted this existing system filter.

    baseline = submit("Print-Job", "uncompressed-control", compressed=False)
    state, log = settle(baseline)
    assert state == "completed", log
    expected_raster, expected_zjs = output(baseline)
    expected_pages = verify(expected_raster, expected_zjs)
    assert len(expected_pages) == 1
    print(f"Uncompressed Print-Job: complete, {len(expected_zjs)} ZJS bytes", flush=True)

    operations = ("Print-Job", "Send-Document")
    for operation in operations:
        job = submit(operation, f"missing-helper-{operation}", compressed=True)
        state, log = settle(job)
        assert state != "completed", log
        assert 'Unable to start filter "gziptoany"' in log, log
        capture = CAPTURE / f"{job}.zjs"
        assert not capture.exists() or capture.stat().st_size == 0, log
        print(f"Gzip {operation} without helper: {state}, zero ZJS bytes", flush=True)

    packaged = Path(os.environ["M1136_LAYOUT_PACKAGE_ROOT"]) / (
        "usr/lib/m1136-independent/cups/filter/gziptoany"
    )
    wrapper = Path("candidate/tools/m1136_gziptoany.py")
    expected = wrapper.read_bytes() if wrapper.exists() else b'#!/bin/sh\nexec /usr/lib/cups/filter/gziptoany "$@"\n'
    assert packaged.read_bytes() == expected
    assert stat.S_IMODE(packaged.stat().st_mode) == 0o555
    shutil.copy2(packaged, FILTER)
    for operation in operations:
        job = submit(operation, f"packaged-helper-{operation}", compressed=True)
        state, log = settle(job)
        assert state == "completed" and f"Started filter {FILTER.resolve()}" in log, log
        raster, zjs = output(job)
        assert zjs == expected_zjs
        assert verify(raster, zjs) == expected_pages
        print(f"Gzip {operation}: complete, ZJS SHA-256 {sha256(zjs).hexdigest()}", flush=True)


if __name__ == "__main__":
    main()
