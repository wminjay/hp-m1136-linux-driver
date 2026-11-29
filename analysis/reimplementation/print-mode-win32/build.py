"""Build the Win32 document event smoke-test disc for WinPE x64."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NATIVE = ROOT / "driver_reimplementation/native"
IMPORTS = {
    "kernel32": (
        "GetACP", "LocalAlloc", "LocalFree", "GetProcessHeap", "HeapAlloc",
        "HeapFree", "MultiByteToWideChar", "WideCharToMultiByte",
    ),
    "msvcrt": ("printf", "exit", "memcpy", "memset"),
    "ntdll": ("__chkstk",),
}


def pin(path):
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("output", "clang", "dlltool", "linker"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--linker-library-path")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir()
    commands = []

    def run(label, *command):
        argv = list(map(str, command))
        env = os.environ.copy()
        if label == "link" and args.linker_library_path:
            env["DYLD_LIBRARY_PATH"] = args.linker_library_path
        result = subprocess.run(argv, cwd=out, env=env, capture_output=True, timeout=90)
        (out / f"{label}.stdout").write_bytes(result.stdout)
        (out / f"{label}.stderr").write_bytes(result.stderr)
        commands.append({"argv": argv, "exit": result.returncode})
        (out / "commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        result.check_returncode()

    flags = [
        "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ffreestanding",
        "-fno-builtin", "-I", NATIVE, "-c",
    ]
    sources = [
        NATIVE / "print_packaging_win32.c", NATIVE / "print_packaging.c", HERE / "client.c",
    ]
    for path in sources:
        run(
            path.stem, args.clang.absolute(), "--target=x86_64-pc-windows-msvc",
            "-fasynchronous-unwind-tables", *flags, path, "-o", path.stem + ".obj",
        )
    run(
        "win32-x86", args.clang.absolute(), "--target=i686-pc-windows-msvc",
        *flags, sources[0], "-o", "win32-x86.obj",
    )

    for dll, exports in IMPORTS.items():
        definition = out / f"{dll}.def"
        definition.write_text(f"LIBRARY {dll}.dll\nEXPORTS\n" + "\n".join(exports) + "\n")
        run(dll, args.dlltool.absolute(), "-m", "i386:x86-64", "-d", definition, "-l", f"{dll}.lib")

    media = out / "media"
    media.mkdir()
    exe = media / "events.exe"
    run(
        "link", args.linker.absolute(), "/nodefaultlib", "/machine:x64",
        "/dynamicbase", "/highentropyva", "/nxcompat", "/Brepro", "/opt:ref",
        "/subsystem:console,6.00", "/entry:packaging_main", f"/out:{exe}",
        *(path.stem + ".obj" for path in sources), *(f"{name}.lib" for name in IMPORTS),
    )

    script = r"""@echo off
set "OUT=X:\m1136-mode-events-01"
if exist "%OUT%\nul" exit /b 90
md "%OUT%"
if errorlevel 1 exit /b 91
ver > "%OUT%\runtime.txt"
"%~dp0events.exe" > "%OUT%\client.txt" 2>&1
set "RESULT=%errorlevel%"
echo EVENTS_EXIT=%RESULT% >> "%OUT%\runtime.txt"
type "%OUT%\runtime.txt"
type "%OUT%\client.txt"
exit /b %RESULT%
"""
    (media / "go.cmd").write_bytes(script.replace("\n", "\r\n").encode("ascii"))
    iso = out / "events.iso"
    run(
        "iso", "/usr/bin/hdiutil", "makehybrid", "-iso", "-joliet",
        "-iso-volume-name", "M1136EVENT", "-joliet-volume-name", "M1136EVENT",
        "-o", iso, media,
    )
    manifest = {
        "sources": {str(p.relative_to(ROOT)): pin(p) for p in sources},
        "media": {p.name: pin(p) for p in sorted(media.iterdir())},
        "x86_object": pin(out / "win32-x86.obj"),
        "iso": pin(iso),
    }
    (out / "build-result.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(iso)


if __name__ == "__main__":
    main()
