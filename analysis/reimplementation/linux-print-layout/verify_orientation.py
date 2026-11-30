"""Exercise Bookworm PDF orientation through a file-only CUPS scheduler."""

import hashlib
import re
import shlex
import subprocess
from pathlib import Path

from verify import A4, URI, pdf, submit, verify


def measure(
    fixture, orientation, disable_auto=False, scaling="fit", number_up=1, name=None
):
    if name is None:
        name = f"{fixture}-{orientation}-{scaling}-{number_up}-{'off' if disable_auto else 'auto'}"
    options = [f"keyword print-scaling {scaling}", f"integer number-up {number_up}"]
    if orientation is not None:
        options.append(f"enum orientation-requested {orientation}")
    if disable_auto:
        options.append("boolean pdfAutoRotate false")
    raster, wire = submit(name, f"{fixture}.pdf", options)
    pages = verify(raster, wire)
    result = Path(f"{name}.ipp").read_text()
    (job_id,) = re.findall(r"^\s+job-id \(integer\) = ([0-9]+)\s*$", result, re.M)
    fields = dict(
        line.split("=", 1)
        for line in Path(f"capture/{job_id}.pdf-options").read_text().splitlines()
    )
    raw_options = fields.pop("job-opts")
    parsed_options = set(shlex.split(raw_options))
    wire_digest = hashlib.sha256(wire).hexdigest()
    print(name, f"wire={wire_digest}", pages, flush=True)
    print("filter", name, raw_options, fields, flush=True)
    assert fields["CONTENT_TYPE"] == "application/pdf"
    assert fields["FINAL_CONTENT_TYPE"] == "application/vnd.cups-raster"
    assert fields["CUPS_FILETYPE"] == "document"
    assert fields["PPD"].endswith("/M1136.ppd")
    assert ("nopdfAutoRotate" in parsed_options) == disable_auto
    return pages, wire_digest, parsed_options, fields


def check_unconfigured_defaults():
    pdf("portrait.pdf", [(*A4, ((70, 700, 18, 18), (430, 145, 55, 25)))])
    pdf("landscape.pdf", [(A4[1], A4[0], ((100, 480, 18, 18), (550, 110, 55, 25)))])
    pdf(
        "rotated.pdf",
        [(*A4, ((97.28, 100, 18, 18), (460.28, 550, 25, 55)))],
        ["/Rotate 90"],
    )
    for fixture in ("portrait", "landscape", "rotated"):
        stock = {}
        overridden = {}
        for orientation in (None, 3, 4, 5, 6):
            original = measure(fixture, orientation)
            manual = measure(fixture, orientation, disable_auto=True)
            stock[orientation], overridden[orientation] = original[1], manual[1]
            expected = (
                {f"orientation-requested={orientation}"} if orientation else set()
            )
            for sample in (original, manual):
                assert {
                    option
                    for option in sample[2]
                    if option.startswith("orientation-requested=")
                } == expected
        assert stock[None] == stock[3]
        if fixture == "portrait":
            assert stock[3] == stock[5] and stock[4] == stock[6]
            assert len({overridden[value] for value in (3, 4, 5, 6)}) == 4
        else:
            for value in (4, 5):
                assert stock[value] == overridden[value]
            for value in (None, 3, 6):
                assert stock[value] != overridden[value]


def check_configured_defaults():
    test = Path("orientation-printer-attrs.test")
    test.write_text("""{
OPERATION Get-Printer-Attributes
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR keyword requested-attributes orientation-requested-default
STATUS successful-ok
DISPLAY orientation-requested-default
}
""")
    for value, spelling in ((3, "portrait"), (4, "landscape")):
        subprocess.run(
            ["lpadmin", "-p", "M1136", "-o", f"orientation-requested-default={value}"],
            check=True,
        )
        reply = subprocess.check_output(["ipptool", "-tv", URI, str(test)], text=True)
        assert f"orientation-requested-default (enum) = {spelling}" in reply
        print("queue", value, spelling, flush=True)
        omitted = measure("landscape", None, name=f"default{value}-omitted")
        explicit = measure("landscape", value, name=f"default{value}-explicit")
        reverse = measure("landscape", 5, name=f"default{value}-explicit5")
        assert f"orientation-requested={value}" in omitted[2] & explicit[2]
        volatile = ("job-uuid=", "time-at-creation=", "time-at-processing=")
        assert all(option.startswith(volatile) for option in omitted[2] ^ explicit[2])
        assert omitted[3] == explicit[3]
        assert omitted[1] == explicit[1]
        assert "orientation-requested=5" in reverse[2]
        assert reverse[1] != omitted[1]


def check_scaling():
    portrait = (*A4, ((180, 575, 18, 18), (370, 250, 55, 25)))
    landscape = (A4[1], A4[0], ((180, 470, 18, 18), (550, 130, 55, 25)))
    rotated = (*A4, ((107.28, 180, 18, 18), (440.28, 550, 25, 55)))
    cropped = (*A4, ((100, 360, 18, 18), (430, 110, 55, 25)))
    preoriented = [landscape, rotated, cropped]
    page_attributes = ["", "/Rotate 90", "/TrimBox [0 0 585 420]"]
    landscape_encodings = ("wide", "rotate-page", "trim-landscape")
    for name, page, attribute in zip(
        landscape_encodings, preoriented, page_attributes, strict=True
    ):
        pdf(f"{name}.pdf", [page], [attribute])
    pdf("tall.pdf", [portrait])
    pdf("mixed.pdf", [portrait, *preoriented], ["", *page_attributes])
    pdf("already-wide.pdf", preoriented, page_attributes)

    for value in (4, 5):
        for scaling in ("none", "auto", "fit", "fill"):
            for fixture in ("tall", *landscape_encodings):
                stock = measure(fixture, value, scaling=scaling)
                override = measure(fixture, value, disable_auto=True, scaling=scaling)
                if fixture == "tall":
                    assert stock[1] != override[1]
                    [page] = override[0]
                    boxes = page["boxes"]
                    assert len(boxes) == 2
                    large = boxes[0] if value == 4 else boxes[1]
                    left, top, right, bottom = large
                    assert bottom - top > right - left
                elif scaling != "fit" and fixture == "rotate-page":
                    assert stock[1] != override[1]
                    assert len(stock[0][0]["boxes"]) == 2
                    assert len(override[0][0]["boxes"]) == 1
                else:
                    assert stock[1] == override[1]
        stock, override = (
            measure("mixed", value, disable_auto=flag)[0] for flag in (False, True)
        )
        assert stock[0] != override[0]
        assert stock[1:] == override[1:]
        stock, override = (
            measure("already-wide", value, disable_auto=flag, number_up=2)[1]
            for flag in (False, True)
        )
        assert stock == override


if __name__ == "__main__":
    check_unconfigured_defaults()
    check_scaling()
    check_configured_defaults()
    print(
        "PASS 108 IPP jobs: orientation options, default provenance, fit parity, and crop counterexample"
    )
