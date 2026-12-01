import argparse
import hashlib
import os
import random
import re
import signal
import struct
import subprocess
import time
from pathlib import Path

from driver_reimplementation import print_zjs as zjs
from driver_reimplementation.print_job import PROLOGUE

URI = "ipp://127.0.0.1:8631/printers/M1136"
A4 = (595.28, 841.89)


def pdf(name, pages, page_attributes=()):
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    page_refs = " ".join(f"{i*2+3} 0 R" for i in range(len(pages)))
    objects.append(
        f"<< /Type /Pages /Count {len(pages)} /Kids [{page_refs}] >>".encode()
    )
    for i, (width, height, marks) in enumerate(pages):
        attributes = page_attributes[i] if page_attributes else ""
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Contents {i*2+4} 0 R {attributes} >>".encode()
        )
        draw = b"0 g\n" + b"".join(
            ("%s %s %s %s re f\n" % box).encode() for box in marks
        )
        objects.append(
            f"<< /Length {len(draw)} >>\nstream\n".encode() + draw + b"endstream"
        )
    source = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(source))
        source += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(source)
    source += f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode()
    source += b"".join(f"{offset:010} 00000 n \n".encode() for offset in offsets)
    source += f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    Path(name).write_bytes(source)


def submit(name, source, options, *, mime="application/pdf", uri=URI):
    test = Path(name + ".test")
    test.write_text(
        """{
OPERATION Print-Job
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR name requesting-user-name root
ATTR name job-name """
        + name
        + f"""
ATTR mimetype document-format {mime}
ATTR boolean ipp-attribute-fidelity false
GROUP job-attributes-tag
ATTR keyword media iso_a4_210x297mm
"""
        + "".join("ATTR " + option + "\n" for option in options)
        + f"""
FILE {source}
STATUS successful-ok
DISPLAY job-id
}}
"""
    )
    result = subprocess.run(
        ("ipptool", "-tv", uri, str(test)), check=True, capture_output=True, timeout=14
    ).stdout
    (Path(name + ".ipp")).write_bytes(result)
    (jid,) = re.findall(rb"^\s+job-id \(integer\) = ([0-9]+)\s*$", result, re.M)
    jid = jid.decode()
    until = time.monotonic() + 30
    while time.monotonic() < until:
        logs = Path("scheduler.log").read_bytes()
        if f"[Job {jid}] Job completed.".encode() in logs:
            break
        if f"[Job {jid}] Job aborted".encode() in logs:
            print(
                b"\n".join(
                    line
                    for line in logs.splitlines()
                    if f"[Job {jid}]".encode() in line
                )[-6000:].decode()
            )
            raise RuntimeError("scheduler aborted job")
        time.sleep(0.1)
    else:
        raise RuntimeError("scheduler did not complete job")
    ras = Path("capture") / (jid + ".ras")
    binary = Path("capture") / (jid + ".zjs")
    return ras.read_bytes(), binary.read_bytes()


def boxes(rows, w):
    regions = []
    data = 0
    ymin = 0
    for y, val in enumerate((*rows, 0)):
        if val and not data:
            ymin = y
        if val:
            data |= val
        elif data:
            bits = f"{data:0{w}b}"
            for match in re.finditer(r"1+", bits):
                regions.append((match.start(), ymin, match.end() - 1, y - 1))
            data = 0
    return regions


def verify(raster, binary, *, decoded_prefix=None):
    assert binary.startswith(PROLOGUE)
    order = {b"3SaR": "<", b"RaS3": ">"}[raster[:4]]
    chunks = zjs.decode_stream(binary[len(PROLOGUE) :])
    index = 4
    out = []
    for i, chunk in enumerate(chunks):
        if chunk.kind != zjs.START_PAGE:
            continue

        def number(offset):
            return struct.unpack_from(order + "I", raster, index + offset)[0]

        px, py, w, h, stride = (number(offset) for offset in (352, 356, 372, 376, 392))
        expected = raster[index + 1796 : index + 1796 + h * stride]
        index += 1796 + h * stride
        k = i + 2
        while chunks[k].kind == zjs.JBIG_HID:
            k += 1
        comp = chunks[i + 1].data + b"".join(
            item.data for item in chunks[i + 2 : k]
        ).rstrip(b"\0")
        bits = subprocess.run(
            ("./decode-jbig",), input=comp, capture_output=True, timeout=10, check=True
        ).stdout
        fields = {item.identifier: item.value for item in chunk.items}
        assert (px, py, w, h, fields[3], fields[4], fields[12], fields[13]) == (
            595,
            842,
            4800,
            6827,
            9,
            1,
            4800,
            6827,
        ), (px, py, w, h, fields)
        assert bits == expected
        if decoded_prefix is not None:
            Path(f"{decoded_prefix}-{len(out) + 1}.pbm").write_bytes(
                f"P4\n{w} {h}\n".encode() + bits
            )
        rows = tuple(
            int.from_bytes(bits[offset : offset + stride], "big")
            for offset in range(0, len(bits), stride)
        )
        b = boxes(rows, w)
        out.append(
            {
                "boxes": b,
                "ink": sum(row.bit_count() for row in rows),
                "sha256": hashlib.sha256(bits).hexdigest(),
            }
        )
    assert index == len(raster)
    return out


def main():
    parser = argparse.ArgumentParser(
        description="Verify PDF layout through isolated CUPS and M1136 ZJS"
    )
    parser.add_argument(
        "--require-conformance",
        action="store_true",
        help="fail when PDF layout limitations are reproduced",
    )
    args = parser.parse_args()
    pdf("orientation.pdf", [(*A4, ((70, 700, 18, 18), (430, 145, 55, 25)))])
    pdf("scale.pdf", [(200, 300, ((55, 100, 80, 60), (25, 250, 10, 10)))])
    pages = [(*A4, ((150, 410, 15 + num * 15, 30),)) for num in range(1, 5)]
    pdf("range.pdf", pages)
    pdf("range-selected.pdf", pages[1:3])
    pdf("landscape.pdf", [(A4[1], A4[0], ((100, 480, 18, 18), (550, 110, 55, 25)))])
    specs = [
        (
            f"orientation-{enum}",
            "orientation.pdf",
            [f"enum orientation-requested {enum}", "keyword print-scaling none"],
        )
        for enum in (3, 4, 5, 6)
    ]
    specs += [
        (f"scale-{mode}", "scale.pdf", [f"keyword print-scaling {mode}"])
        for mode in ("none", "fit")
    ]
    specs += [
        ("range-all", "range.pdf", []),
        ("range-2-3", "range.pdf", ["rangeOfInteger page-ranges 2-3"]),
    ]
    specs += [
        (
            f"nup-{layout}",
            "range.pdf",
            [
                "rangeOfInteger page-ranges 2-3",
                "integer number-up 2",
                f"keyword number-up-layout {layout}",
            ],
        )
        for layout in ("lrtb", "rltb")
    ]
    specs += [
        (
            f"auto-fit-{enum}",
            "orientation.pdf",
            [f"enum orientation-requested {enum}", "keyword print-scaling fit"],
        )
        for enum in (3, 4, 5, 6)
    ]
    specs += [
        (
            f"manual-{enum}",
            "orientation.pdf",
            [
                f"enum orientation-requested {enum}",
                "keyword print-scaling fit",
                "boolean pdfAutoRotate false",
            ],
        )
        for enum in (3, 4, 5, 6)
    ]
    specs += [
        ("landscape-default", "landscape.pdf", []),
        ("nup-full", "range.pdf", ["integer number-up 2"]),
        ("nup-selected", "range-selected.pdf", ["integer number-up 2"]),
    ]
    results = {}
    for name, source, options in specs:
        raster, binary = submit(name, source, options)
        results[name] = verify(raster, binary)
        print(name, results[name], flush=True)
        print(f"wire {name} {hashlib.sha256(binary).hexdigest()}", flush=True)
    print(
        f"Completed {len(results)} IPP jobs and {sum(map(len, results.values()))} impressions"
    )
    native = os.getenv("M1136_LAYOUT_NATIVE_RANGES") == "1"
    check_layout(results, args.require_conformance, native)
    if native:
        verify_native_ranges()


def check_layout(results, require_conformance, native):
    def single(name):
        (page,) = results[name]
        return page

    def width(rectangle):
        left, _, right, _ = rectangle
        return right - left + 1

    def height(rectangle):
        _, top, _, bottom = rectangle
        return bottom - top + 1

    assert results["range-2-3"] == results["range-all"][1:3], "incorrect input range"
    assert [width(page["boxes"][0]) for page in results["range-all"]] == [
        250,
        375,
        500,
        625,
    ]
    none, fit = (single(f"scale-{mode}")["boxes"][1] for mode in ("none", "fit"))
    assert (width(none), height(none)) == (
        667,
        501,
    ), "none did not preserve 80 by 60 points"
    assert 2.72 < width(fit) / width(none) < 2.74
    assert 2.72 < height(fit) / height(none) < 2.74
    assert height(single("landscape-default")["boxes"][0]) > width(
        single("landscape-default")["boxes"][0]
    )

    manual = [single(f"manual-{orientation}") for orientation in (3, 4, 5, 6)]
    assert len({page["sha256"] for page in manual}) == 4
    for index, page in enumerate(manual):
        big_rectangle = max(page["boxes"], key=lambda box: width(box) * height(box))
        assert (height(big_rectangle) > width(big_rectangle)) == (index in (1, 2))
        assert (big_rectangle == page["boxes"][0]) == (index in (1, 3))

    known_failures = []
    auto_fit = [single(f"auto-fit-{orientation}") for orientation in (3, 4, 5, 6)]
    orientation = [single(f"orientation-{orientation}") for orientation in (3, 4, 5, 6)]
    for mode, pages in (("fit", auto_fit), ("none", orientation)):
        if pages[0] == pages[2] and pages[1] == pages[3] and pages[0] != pages[1]:
            known_failures.append(
                f"{mode}: PDF orientation 3=5 and 4=6 with default auto-rotation"
            )
        else:
            assert (
                len({page["sha256"] for page in pages}) == 4
            ), f"unexpected orientation result ({mode})"

    first, second = results["nup-full"]
    left_to_right = single("nup-lrtb")
    right_to_left = single("nup-rltb")
    selected = single("nup-selected")
    assert len({page["sha256"] for page in (first, second, selected)}) == 3
    assert all(
        abs(height(left) - height(right)) <= 1
        for left, right in zip(
            left_to_right["boxes"], reversed(right_to_left["boxes"]), strict=True
        )
    )
    assert height(left_to_right["boxes"][0]) > height(left_to_right["boxes"][1])
    assert height(right_to_left["boxes"][0]) < height(right_to_left["boxes"][1])
    if left_to_right == second and not native:
        known_failures.append(
            "PDF page-ranges=2-3 with number-up=2 emits source pages 3-4"
        )
    else:
        assert (
            left_to_right == selected
        ), "wrong content from page-ranges with number-up"

    for failure in known_failures:
        print(f"KNOWN FAILURE {failure}")
    if require_conformance and known_failures:
        raise SystemExit(1)
    print(
        f"PASS ZJS/raster parity and layout checks, {len(known_failures)} known failures"
    )


def verify_native_ranges():
    pages = [
        (*A4, ((90, 520, page * 20 + 15, 30), (300, 145, 19, 56))) for page in range(4)
    ]
    boxes = (
        "/CropBox [0 0 595 841]",
        "/CropBox [20 36 570 810] /Rotate 90",
        "/CropBox [0 0 595 841]",
        "/CropBox [25 15 560 780] /Rotate 180",
    )
    pdf("boxes-full.pdf", pages, boxes)
    pdf("boxes-selected.pdf", [pages[1], pages[3]], [boxes[1], boxes[3]])
    options = [
        "integer number-up 2",
        "enum orientation-requested 6",
        "keyword print-scaling fit",
    ]
    expected = submit("boxes-selected", "boxes-selected.pdf", options)
    options += ["rangeOfInteger page-ranges 2-2,4-4"]
    selected = submit("boxes-multi-ranges", "boxes-full.pdf", options)
    assert verify(*selected) == verify(*expected)
    assert selected[1] == expected[1]

    def encrypt(path, user_password, permission):
        with open(path, "wb") as destination:
            subprocess.run(
                [
                    "/usr/bin/qpdf",
                    "--encrypt",
                    user_password,
                    "test-owner-password",
                    "256",
                    f"--print={permission}",
                    "--",
                    "boxes-full.pdf",
                    "-",
                ],
                stdout=destination,
                check=True,
            )

    encrypt("printable.pdf", "", "low")
    printable = submit("printable-ranges", "printable.pdf", options)
    assert verify(*printable) == verify(*expected)
    assert printable[1] == expected[1]
    encrypt("restricted.pdf", "", "none")
    encrypt("password.pdf", "test-user-password", "full")

    verify_filter_process()
    print(
        "PASS native PDF selection, encrypted permissions, exit status and cancellation"
    )


def verify_filter_process():
    program = "./serverbin/filter/pdftopdf"
    args = [
        program,
        "100",
        "root",
        "PDF range test",
        "1",
        "number-up=2 page-ranges=1-1",
    ]
    env = {
        **os.environ,
        "CONTENT_TYPE": "application/pdf",
        "PPD": str(Path("config/ppd/M1136.ppd").resolve()),
        "TMPDIR": str(Path("temp").resolve()),
    }
    for filename, message in (
        ("restricted.pdf", b"does not permit printing"),
        ("password.pdf", b"invalid password"),
    ):
        result = subprocess.run(
            [*args, filename], env=env, capture_output=True, timeout=5
        )
        assert result.returncode != 0 and result.stdout == b"", (
            filename,
            result.stderr,
        )
        assert message in result.stderr, (filename, result.stderr)

    random_source = random.Random(9)
    marks = tuple(
        (random_source.randrange(500), random_source.randrange(800), 5, 8)
        for _ in range(12000)
    )
    pdf("heavy.pdf", [(*A4, marks)])
    # No reader simulates a downstream filter exiting during composition.
    reader, writer = os.pipe()
    os.close(reader)
    with os.fdopen(writer, "wb") as downstream_failure:
        result = subprocess.run(
            [*args, "heavy.pdf"],
            env=env,
            stdout=downstream_failure,
            stderr=subprocess.PIPE,
            timeout=10,
        )
        assert result.returncode != 0, result.stderr

    names_before = set(Path("temp").iterdir())
    for path in (None, "heavy.pdf"):
        process = subprocess.Popen(
            args if path is None else [*args, path],
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            pipesize=4096,
        )
        try:
            proc = Path(f"/proc/{process.pid}")
            until = time.monotonic() + 6
            while process.poll() is None and time.monotonic() < until:
                if path is None:
                    # Input validation waits on stdin with an unlinked input spool.
                    # The selection-output spool is not created until input settles.
                    if any(
                        path.startswith(env["TMPDIR"] + "/") and path.endswith(" (deleted)")
                        for path in (os.readlink(fd) for fd in (proc / "fd").iterdir())
                    ):
                        break
                elif (proc / "exe").resolve() == Path("/usr/lib/cups/filter/pdftopdf"):
                    # The original PID is now the upstream binary, blocked on output.
                    break
                time.sleep(0.01)
            else:
                raise AssertionError(
                    f"did not reach cancellable filter state for {path}"
                )
            process.terminate()
            assert process.wait(timeout=5) in (-signal.SIGTERM, 0)
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=5)
    assert set(Path("temp").iterdir()) == names_before


if __name__ == "__main__":
    main()
