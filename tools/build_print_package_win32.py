"""Build the unsigned native M1136 v3 print driver package for local validation."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pefile

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "driver_reimplementation/native"
COMPONENTS = {
    "ddi": (
        "m1136_print_device.dll",
        {"DrvEnableDriver", "DrvDisableDriver", "DrvQueryDriverInfo"},
        {"gdi32.dll", "kernel32.dll", "winspool.drv"},
    ),
    "queue": (
        "m1136_print_config.dll",
        {"DrvDocumentEvent", "DrvDocumentProperties", "DrvPrinterEvent", "DrvDeviceCapabilities",
         "DrvConvertDevMode", "DrvDocumentPropertySheets"},
        {"kernel32.dll", "ntdll.dll", "winspool.drv", "user32.dll"},
    ),
    "processor": (
        "m1136_print_processor.dll",
        {"ClosePrintProcessor", "ControlPrintProcessor", "EnumPrintProcessorDatatypesW",
         "GetPrintProcessorCapabilities", "OpenPrintProcessor", "PrintDocumentOnPrintProcessor"},
        {"kernel32.dll", "spoolss.dll"},
    ),
    "monitor": (
        "m1136_print_monitor.dll",
        {"InitializeMonitorEx", "InitializePrintMonitor", "InitializePrintMonitor2",
         "M1136LMFactorySnapshot", "M1136LMPlanLaunch"},
        {"advapi32.dll", "kernel32.dll", "msvcrt.dll", "userenv.dll", "wtsapi32.dll"},
    ),
    "status": (
        "m1136-status.exe",
        set(),
        {"advapi32.dll", "cfgmgr32.dll", "kernel32.dll", "setupapi.dll", "user32.dll", "winspool.drv"},
    ),
}
BUILDERS = {
    "monitor": ("language_monitor_factory", "m1136_language_monitor_factory_partial.dll"),
    "status": ("status_gui", "m1136-status.exe"),
}
MONITOR = "M1136 Independent Language Monitor"


def check_binary(path, machine, expected_exports, expected_imports):
    with pefile.PE(str(path)) as pe:
        dll = path.suffix.lower() == ".dll"
        if (pe.FILE_HEADER.Machine != machine or pe.is_dll() != dll
                or (not dll and (not pe.is_exe() or pe.OPTIONAL_HEADER.Subsystem != 2))):
            raise ValueError(f"Wrong architecture or file type for {path}")
        export_table = getattr(pe, "DIRECTORY_ENTRY_EXPORT", None)
        exports = {entry.name.decode("ascii") for entry in export_table.symbols} if export_table else set()
        imports = {entry.dll.decode("ascii").lower() for entry in pe.DIRECTORY_ENTRY_IMPORT}
        if exports != expected_exports or imports != expected_imports:
            raise ValueError(f"Unexpected PE contract for {path}: {exports}, {imports}")
        return {"machine": machine, "exports": sorted(exports), "imports": sorted(imports)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "clang", "dlltool", "linker"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--linker-library-path")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir()
    work = output / "build"
    package = output / "driver"
    work.mkdir()
    package.mkdir()
    binary_info = {}
    for arch, directory, machine in (("x86", "x86", 0x14c), ("x64", "amd64", 0x8664)):
        destination = package / directory
        destination.mkdir()
        for kind, (filename, exports, imports) in COMPONENTS.items():
            build = work / f"{directory}-{kind}"
            builder, source_name = BUILDERS.get(kind, (f"print_{kind}", filename))
            command = [
                sys.executable, ROOT / "tools" / f"build_{builder}_win32.py",
                "--arch", arch, "--output", build,
                "--clang", args.clang.absolute(), "--dlltool", args.dlltool.absolute(),
                "--linker", args.linker.absolute(),
            ]
            if args.linker_library_path:
                command.extend(("--linker-library-path", args.linker_library_path))
            if kind == "ddi":
                command.append("--independent-imf")
            subprocess.run(list(map(str, command)), check=True)
            source = build / source_name
            relative = f"{directory}/{filename}"
            binary_info[relative] = check_binary(source, machine, exports, imports)
            shutil.copyfile(source, destination / filename)
    for name in ("m1136print.inf", "m1136print.sdd"):
        # Use CRLF in the staging package for Windows tools.
        lines = (NATIVE / name).read_bytes().splitlines()
        (package / name).write_bytes(b"\r\n".join(lines) + b"\r\n")

    files = {}
    for path in sorted(package.rglob("*")):
        if path.is_file():
            relative = path.relative_to(package).as_posix()
            data = path.read_bytes()
            files[relative] = {
                "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                **binary_info.get(relative, {}),
            }
    (output / "manifest.json").write_text(json.dumps({
        "driver": "M1136 Independent Print", "processor": "M1136Imf",
        "language_monitor": MONITOR,
        "queue_datatype": "IMF", "catalog": "pending", "files": files,
    }, sort_keys=True, indent=2) + "\n")
    print(package)


if __name__ == "__main__":
    main()
