"""Exercise standard IPP quality and explicit PPD switches through CUPS."""
import hashlib
from pathlib import Path
import struct
import subprocess
import zlib

from driver_reimplementation import print_zjs as zjs
from driver_reimplementation.print_job import PROLOGUE
from verify import A4, pdf, submit, verify

URI = "ipp://%2Ftmp%2Fm1136-layout%2Fcups.sock/printers/"
DRAFT = "enum print-quality 3"
NORMAL = "enum print-quality 4"
TONER_ON = "name EconoMode On"
TONER_OFF = "name EconoMode Off"
RET_OFF = "name RET Off"


def capabilities(queue, supported):
    test = Path("quality-capabilities.test")
    test.write_text("""{
OPERATION Get-Printer-Attributes
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR keyword requested-attributes print-quality-supported,print-quality-default
STATUS successful-ok
DISPLAY print-quality-supported
DISPLAY print-quality-default
}
""")
    result = subprocess.run(["ipptool", "-tv", URI + queue, test], check=True,
                            capture_output=True, text=True, timeout=10).stdout
    values = {line.split(" ", 1)[0]: line.split(" = ", 1)[1] for line in map(str.strip, result.splitlines())
              if line.startswith(("print-quality-supported (", "print-quality-default ("))}
    assert values == {"print-quality-supported": supported, "print-quality-default": "normal"}, result
    print(queue, values, flush=True)


def png_fixture():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = [b"\x00" + (b"\xff" * 20 + b"\x00" * 40 + b"\xff" * 20 if 20 <= y < 40
                       else b"\xff" * 80) for y in range(60)]
    Path("quality.png").write_bytes(b"\x89PNG\r\n\x1a\n"
                                   + chunk(b"IHDR", struct.pack(">IIBBBBB", 80, 60, 8, 0, 0, 0, 0))
                                   + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))


def run_case(queue, source, mime, label, options, toner, ret):
    name = f"{queue}-{Path(source).suffix[1:]}-{label}"
    raster, wire = submit(name, source, options, mime=mime, uri=URI + queue)
    pages = [chunk for chunk in zjs.decode_stream(wire[len(PROLOGUE):]) if chunk.kind == zjs.START_PAGE]
    assert len(pages) == 1
    fields = {item.identifier: item.value for item in pages[0].items}
    assert (fields[23], fields.get(22)) == (toner, 1 if ret else None), (name, fields)
    order = {b"3SaR": "<", b"RaS3": ">"}[raster[:4]]
    assert struct.unpack_from(order + "2I", raster, 4 + 488) == (toner, int(not ret)), name
    assert struct.unpack_from(order + "2I", raster, 4 + 276) == (600, 600), name
    pixels, = verify(raster, wire)
    assert pixels["ink"], name
    print(name, toner, "RET" if ret else "no RET", hashlib.sha256(wire).hexdigest(),
          "pixels=" + pixels["sha256"], flush=True)
    return wire, pixels


def main():
    capabilities("Baseline", "normal")
    capabilities("M1136", "draft,normal")
    pdf("quality.pdf", [(*A4, ((90, 150, 80, 120), (305, 611, 58, 18)))])
    png_fixture()
    subprocess.run(["./make-quality-raster", "pwg", "quality.pwg"], check=True, timeout=10)
    subprocess.run(["./make-quality-raster", "apple", "quality.urf"], check=True, timeout=10)
    for source, mime in (("quality.pdf", "application/pdf"), ("quality.png", "image/png"),
                         ("quality.pwg", "image/pwg-raster"), ("quality.urf", "image/urf")):
        def job(queue, label, options=(), toner=0, ret=True):
            return run_case(queue, source, mime, label, options, toner, ret)

        legacy = job("Baseline", "default")
        manual = job("Baseline", "toner-save", [TONER_ON], toner=1)
        assert manual[1] == legacy[1]
        assert job("M1136", "default") == legacy
        assert job("M1136", "draft", [DRAFT], toner=1) == manual
        if mime == "application/pdf":
            assert job("M1136", "normal", [NORMAL]) == legacy
            assert job("M1136", "draft-with-toner-off", [DRAFT, TONER_OFF]) == legacy
            assert job("M1136", "normal-with-toner-on", [NORMAL, TONER_ON], toner=1) == manual
            assert job("M1136", "draft-with-apple-ticket",
                       [DRAFT, "keyword print-color-mode monochrome",
                        "name com.apple.print.DocumentTicket.PMSpoolFormat application/pdf"], toner=1) == manual
            legacy_no_ret = job("Baseline", "toner-save-without-ret", [TONER_ON, RET_OFF], toner=1, ret=False)
            assert job("M1136", "draft-without-ret", [DRAFT, RET_OFF], toner=1, ret=False) == legacy_no_ret
            assert legacy_no_ret[1] == legacy[1]
    print("Draft, Normal, explicit Toner Save and RET, and exact 600 dpi pixels passed on isolated CUPS")


if __name__ == "__main__":
    main()
