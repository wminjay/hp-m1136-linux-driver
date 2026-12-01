"""Compare ranged PDF N-up jobs with independently preselected source pages."""
import hashlib
import re
import shlex
import subprocess
from pathlib import Path

from verify import A4, URI, pdf, submit, verify


N_UP = (2, 4, 6, 9, 16)


def check_capabilities():
    names = ("number-up-supported", "copies-supported", "sides-supported",
             "multiple-document-handling-supported")
    test = Path("nup-capabilities.test")
    test.write_text("""{
OPERATION Get-Printer-Attributes
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR keyword requested-attributes """ + ",".join(names) + """
STATUS successful-ok
""" + "".join(f"DISPLAY {name}\n" for name in names) + "}\n")
    result = subprocess.run(("ipptool", "-tv", URI, str(test)), check=True, capture_output=True,
                            text=True, timeout=14).stdout
    Path("nup-capabilities.ipp").write_text(result)
    values = {match[1]: match[2] for match in re.finditer(r"^\s+([\w-]+) \([^\n]+\) = (.*)$", result, re.M)}
    assert set(map(int, values["number-up-supported"].split(","))) == {1, *N_UP}, values
    low, high = map(int, values["copies-supported"].split("-"))
    assert low <= 2 <= high and "one-sided" in values["sides-supported"].split(","), values
    assert {f"separate-documents-{mode}-copies" for mode in ("collated", "uncollated")} <= set(
        values["multiple-document-handling-supported"].split(",")), values
    print("Stock scheduler capabilities:", {name: values[name] for name in names}, flush=True)


def effective_options(name):
    job_id, = re.findall(rb"^\s+job-id \(integer\) = ([0-9]+)\s*$",
                        Path(name + ".ipp").read_bytes(), re.M)
    tokens = shlex.split(Path("capture", job_id.decode() + ".options").read_text())
    return dict(token.split("=", 1) for token in tokens if "=" in token)


def compare(label, preselected, ranges, nup, handling=None):
    options = [f"integer number-up {nup}", "keyword sides one-sided"]
    if handling:
        options += ["integer copies 2", f"keyword multiple-document-handling {handling}"]
    control = submit(label + "-control", preselected, options)
    job = submit(label + "-range", "nup-range-source.pdf", options + [f"rangeOfInteger page-ranges {ranges}"])
    for name in (label + "-control", label + "-range"):
        effective = effective_options(name)
        assert effective.get("number-up") == str(nup) and effective.get("sides") == "one-sided", (name, effective)
        if handling:
            assert effective.get("multiple-document-handling") == handling, (name, effective)
    assert job[1] == control[1], ("ranged and preselected complete ZJS differ", label)
    result = verify(*job)
    assert result == verify(*control) and all(page["ink"] for page in result), ("raster impressions differ", label)
    print(f"{label}: {len(result)} ZJS pages, wire {hashlib.sha256(job[1]).hexdigest()}", flush=True)
    return [page["sha256"] for page in result]


def main():
    check_capabilities()
    pages = [(*A4, ((80 + 9 * index, 520, 30 + 3 * index, 42),
                     (365, 130 + 11 * index, 26, 58))) for index in range(21)]
    pdf("nup-range-source.pdf", pages)
    for nup in N_UP:
        # The selected sequence spans two sheets and skips both the first
        # source page and two pages immediately before the second sheet.
        chosen = [*pages[1 : nup + 1], pages[nup + 3], pages[nup + 4]]
        preselected = f"nup-{nup}-preselected.pdf"
        pdf(preselected, chosen)
        ranges = f"2-{nup + 1},{nup + 4}-{nup + 5}"
        label = f"nup-{nup}"
        single = compare(label, preselected, ranges, nup)
        assert len(single) == 2 and single[0] != single[1], (label, single)
        if nup in (2, 4):
            for mode in ("collated", "uncollated"):
                copies = compare(f"{label}-{mode}", preselected, ranges, nup,
                                 f"separate-documents-{mode}-copies")
                order = single * 2 if mode == "collated" else [page for page in single for _ in range(2)]
                assert copies == order, (label, mode, copies, order)
    print("PASS PDF range selection at every supported N-up and both one-sided copy orderings")


if __name__ == "__main__":
    main()
