#!/usr/bin/env python3
"""Extract the amd64 en-US WinPE image and .NET prerequisites from ADK 19041."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


# Released in the Windows 10 version 2004 WinPE add-on republished in May 2025.
# The Burn manifest pins each cabinet. The two MSI File and Media tables
# identify the architecture, language, member name, and extracted byte count.
CABINETS = {
    "6d3c63e785ac9ac618ae3f1416062098.cab": (
        "87cddd3040ccbe736c5c7bcde0de18ac80f42d7a",
        "f033c1e5c2827dcf449783a7d9a53a845dd51475b5788c8cc4729f0b63d6a324",
        {"winpe.wim": ("filad61cf00c94775125d186add4ac43371", 267703373)},
    ),
    "9722214af0ab8aa9dffb6cfdafd937b7.cab": (
        "a3fc6cf4fbe0fced75b80c42cdbe58808774b7c0",
        "95197f68e6eb45211e812e083bd3cb529c4a28e029159dd680e1d0fffaa066c3",
        {
            "WinPE-WMI.cab": ("filb8eaee8243f0d40642def467974eb651", 6448199),
            "WinPE-WMI_en-us.cab": ("filbb678484bf755f7c705cd3d64de8650a", 341251),
            "WinPE-NetFx.cab": ("filacfdff6b0ca55226d12bdcb8583fe7f7", 96255232),
            "WinPE-NetFx_en-us.cab": ("file9a936e5ede3992f52f1a5bab157c350", 143454),
        },
    ),
}


def digest(path, algorithm):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def prepare(source, output, extractor):
    output = output.resolve()
    if output.exists():
        raise FileExistsError(output)
    receipt = {"adk": "10.1.19041.5856", "architecture": "amd64",
               "language": "en-us", "inputs": {}, "files": {}}
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".winpe-netfx-") as work:
        stage = Path(work) / "media"
        stage.mkdir()
        for name, (manifest_sha1, pinned_sha256, members) in CABINETS.items():
            cabinet = source / name
            if digest(cabinet, "sha256") != pinned_sha256 or digest(cabinet, "sha1") != manifest_sha1:
                raise ValueError(f"ADK cabinet hash mismatch for {cabinet}")
            receipt["inputs"][name] = {"manifest_sha1": manifest_sha1, "sha256": pinned_sha256}
            subprocess.run([str(extractor), "e", "-y", f"-o{stage}", str(cabinet),
                            *(member for member, _ in members.values())], check=True)
            for filename, (member, size) in members.items():
                path = stage / member
                if path.stat().st_size != size:
                    raise ValueError(f"MSI size mismatch for {member}")
                destination = stage / filename
                path.rename(destination)
                receipt["files"][filename] = {"member": member, "bytes": size,
                                              "sha256": digest(destination, "sha256")}
        (stage / "sources.json").write_text(json.dumps(receipt, indent=2) + "\n")
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adk-layout", required=True, type=Path, help="directory containing the CABs")
    parser.add_argument("--output", required=True, type=Path, help="new output directory")
    parser.add_argument("--extractor", required=True, type=Path, help="path to 7zz")
    args = parser.parse_args()
    prepare(args.adk_layout, args.output, args.extractor.resolve())


if __name__ == "__main__":
    main()
