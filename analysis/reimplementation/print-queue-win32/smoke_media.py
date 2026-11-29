"""Build a read-only WinPE disc to check the print configuration DLL's loader ABI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("output", "dll", "clang", "dlltool", "linker"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--linker-library-path")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir()
    media = out / "media"
    media.mkdir()
    shutil.copyfile(args.dll, media / "m1136_print_config.dll")

    def run(label, *command):
        env = os.environ.copy()
        if label == "link" and args.linker_library_path:
            env["DYLD_LIBRARY_PATH"] = args.linker_library_path
        argv = list(map(str, command))
        result = subprocess.run(argv, cwd=out, env=env, capture_output=True, timeout=90)
        (out / f"{label}.stdout").write_bytes(result.stdout)
        (out / f"{label}.stderr").write_bytes(result.stderr)
        result.check_returncode()

    run("compile", args.clang.absolute(), "--target=x86_64-pc-windows-msvc", "-O2",
        "-std=c11", "-Wall", "-Wextra", "-Werror", "-ffreestanding", "-I",
        ROOT / "driver_reimplementation/native", "-c", HERE / "client.c", "-o", "client.obj")
    for dll, names in {
        "kernel32": ("LoadLibraryW", "GetProcAddress", "FreeLibrary", "GetLastError"),
        "msvcrt": ("printf", "exit"),
    }.items():
        definition = out / f"{dll}.def"
        definition.write_text(f"LIBRARY {dll}.dll\nEXPORTS\n" + "\n".join(names) + "\n")
        run(dll, args.dlltool.absolute(), "-m", "i386:x86-64", "-d", definition, "-l", f"{dll}.lib")
    run("link", args.linker.absolute(), "/nodefaultlib", "/machine:x64",
        "/dynamicbase", "/nxcompat", "/Brepro", "/subsystem:console,6.00",
        "/entry:smoke_main", f"/out:{media / 'queue.exe'}",
        "client.obj", "kernel32.lib", "msvcrt.lib")
    script = r"""@echo off
set "OUT=X:\m1136-queue-smoke-01"
if exist "%OUT%\nul" exit /b 90
md "%OUT%"
if errorlevel 1 exit /b 91
ver > "%OUT%\runtime.txt"
pushd "%~dp0"
if errorlevel 1 exit /b 92
queue.exe > "%OUT%\client.txt" 2>&1
set "RESULT=%errorlevel%"
popd
echo QUEUE_EXIT=%RESULT% >> "%OUT%\runtime.txt"
type "%OUT%\runtime.txt"
type "%OUT%\client.txt"
exit /b %RESULT%
"""
    (media / "go.cmd").write_bytes(script.replace("\n", "\r\n").encode("ascii"))
    iso = out / "queue.iso"
    run("iso", "/usr/bin/hdiutil", "makehybrid", "-iso", "-joliet",
        "-iso-volume-name", "M1136QUEUE", "-joliet-volume-name", "M1136QUEUE", "-o", iso, media)
    artifacts = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in [iso, *sorted(media.iterdir())]}
    (out / "hashes.json").write_text(json.dumps(artifacts, indent=2) + "\n")
    print(iso)


if __name__ == "__main__":
    main()
