"""Build the independent Win32 print queue configuration DLL."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess

ROOT = Path(__file__).resolve().parent.parent
NATIVE = ROOT / "driver_reimplementation/native"
MODULES = (
    "queue_win32", "packaging_win32", "packaging", "sdd", "defaults",
    "parameters", "devparams", "context", "mode", "document_ui_win32",
)
KERNEL32 = {
    "CloseHandle": 4, "CreateFileW": 28, "GetCurrentProcessId": 0,
    "GetFileSizeEx": 8, "GetLastError": 0, "GetLocaleInfoW": 16, "GetModuleHandleExW": 12,
    "GetProcessHeap": 0, "GetVersionExW": 4, "HeapAlloc": 12,
    "HeapFree": 12, "LocalAlloc": 8, "LocalFree": 4,
    "MultiByteToWideChar": 24, "ReadFile": 20, "SetLastError": 4, "WideCharToMultiByte": 32,
}
SPOOLER = {"ClosePrinter": 4, "GetPrinterDataA": 24, "GetPrinterDriverW": 24,
           "GetPrinterW": 20, "OpenPrinterW": 12}
EXPORTS = {
    "DrvDocumentEvent": 28, "DrvDocumentProperties": 24, "DrvPrinterEvent": 16,
    "DrvDeviceCapabilities": 20, "DrvConvertDevMode": 20, "DrvDocumentPropertySheets": 8,
}


def pin(path):
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", choices=("x86", "x64"), required=True)
    for tool in ("output", "clang", "dlltool", "linker"):
        parser.add_argument("--" + tool, type=Path, required=True)
    parser.add_argument("--linker-library-path")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir()
    x86 = args.arch == "x86"
    commands = []

    def run(label, *command):
        argv = list(map(str, command))
        env = os.environ.copy()
        if label == "link" and args.linker_library_path:
            env["DYLD_LIBRARY_PATH"] = args.linker_library_path
        result = subprocess.run(argv, cwd=output, env=env, capture_output=True, timeout=90)
        (output / f"{label}.stdout").write_bytes(result.stdout)
        (output / f"{label}.stderr").write_bytes(result.stderr)
        commands.append({"argv": argv, "exit": result.returncode})
        (output / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        result.check_returncode()

    objects = []
    for module in MODULES:
        source = NATIVE / f"print_{module}.c"
        name = source.with_suffix(".obj").name
        run(
            module, args.clang.absolute(),
            "--target=" + ("i686" if x86 else "x86_64") + "-pc-windows-msvc",
            "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ffreestanding",
            "-fno-builtin", "-fno-ident", "-c", source, "-o", name,
        )
        objects.append(name)

    runtime = {"memcpy": None, "memset": None}
    if x86:
        runtime.update({"_chkstk": None, "_aulldiv": None})
    else:
        runtime["__chkstk"] = None
    libraries = {
        "kernel32.dll": KERNEL32,
        "winspool.drv": SPOOLER,
        "user32.dll": {"MessageBoxW": 16},
        "ntdll.dll": runtime,
    }
    import_libs = []
    for dll, entries in libraries.items():
        definition = output / f"{dll}.def"
        names = [f"{name}@{stack}" if x86 and stack is not None else name
                 for name, stack in entries.items()]
        definition.write_text(f"LIBRARY {dll}\nEXPORTS\n" + "\n".join(names) + "\n")
        library = f"{dll}.lib"
        flags = ["-k"] if x86 and dll != "ntdll.dll" else []
        run(dll, args.dlltool.absolute(), "-m", "i386" if x86 else "i386:x86-64",
            *flags, "-d", definition, "-l", library)
        import_libs.append(library)

    exports = output / "exports.def"
    names = [f"{name}=_{name}@{stack}" if x86 else name for name, stack in EXPORTS.items()]
    exports.write_text("LIBRARY m1136_print_config\nEXPORTS\n" + "\n".join(names) + "\n")
    artifact = output / "m1136_print_config.dll"
    mitigations = ["/safeseh"] if x86 else ["/highentropyva"]
    run(
        "link", args.linker.absolute(), "/dll", "/noentry", "/nodefaultlib",
        f"/machine:{args.arch}", "/subsystem:windows,6.00", "/dynamicbase",
        "/nxcompat", "/Brepro", *mitigations, f"/def:{exports}", f"/out:{artifact}",
        *objects, *import_libs,
    )
    raw = artifact.read_bytes()
    pe, = struct.unpack_from("<I", raw, 0x3c)
    machine, = struct.unpack_from("<H", raw, pe + 4)
    assert raw[pe:pe + 4] == b"PE\0\0" and machine == (0x14c if x86 else 0x8664)
    sources = [NATIVE / f"print_{module}.{extension}" for module in MODULES
               for extension in ("c", "h")]
    result = {
        "arch": args.arch, "exports": list(EXPORTS), "imports": sorted(libraries),
        "sources": {str(path.relative_to(ROOT)): pin(path) for path in sources},
        "artifact": pin(artifact),
    }
    (output / "build-result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(artifact)


if __name__ == "__main__":
    main()
