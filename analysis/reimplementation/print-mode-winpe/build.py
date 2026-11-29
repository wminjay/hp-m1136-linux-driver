"""Link the existing SU/PDEV fixture suite as a WinPE x64 console program."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NATIVE = ROOT / "driver_reimplementation/native"
MODULES = ("mode", "parameters", "devparams", "context", "ddi", "document", "packaging")
FIXTURE = ROOT / "analysis/reimplementation/print-mode-packaging/original-03/cases.bin"
CRT = (
    "abort", "calloc", "exit", "fclose", "fopen", "fread", "free", "fseek",
    "ftell", "malloc", "memcmp", "memcpy", "memset", "printf", "rewind", "vprintf",
)


def pin(path):
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("output", "clang", "dlltool", "linker"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--linker-library-path")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir()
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

    c_files = [NATIVE / f"print_{name}.c" for name in MODULES]
    c_files += [ROOT / "test_print_packaging.c", HERE / "client.c"]
    headers = [
        NATIVE / f"print_{name}.h" for name in MODULES if name != "document"
    ] + [NATIVE / "print_ddi_internal.h", *sorted((HERE / "include").glob("*.h"))]
    sources = {str(path.relative_to(ROOT)): pin(path) for path in c_files + headers}
    objects = []
    for path in c_files:
        obj = path.with_suffix(".obj").name
        run(
            path.stem, args.clang.resolve(), "--target=x86_64-pc-windows-msvc",
            "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ffreestanding",
            "-fno-builtin", "-fasynchronous-unwind-tables", "-I", HERE / "include",
            "-I", NATIVE, "-c", path, "-o", obj,
        )
        objects.append(obj)

    libraries = []
    for dll, exports in (("msvcrt", CRT), ("ntdll", ("__chkstk",))):
        definition = output / f"{dll}.def"
        definition.write_text(f"LIBRARY {dll}.dll\nEXPORTS\n" + "\n".join(exports) + "\n")
        library = f"{dll}.lib"
        run(dll, args.dlltool.absolute(), "-m", "i386:x86-64", "-d", definition, "-l", library)
        libraries.append(library)

    media = output / "media"
    media.mkdir()
    executable = media / "packaging-test.exe"
    run(
        "link", args.linker.absolute(), "/nodefaultlib", "/machine:x64",
        "/dynamicbase", "/highentropyva", "/nxcompat", "/Brepro", "/opt:ref",
        "/subsystem:console,6.00", "/entry:packaging_test_start", f"/out:{executable}",
        *objects, *libraries,
    )
    shutil.copyfile(FIXTURE, media / "cases.bin")
    script = r"""@echo off
set "OUT=X:\m1136-mode-winpe-01"
if exist "%OUT%\nul" exit /b 90
md "%OUT%"
if errorlevel 1 exit /b 91
ver > "%OUT%\runtime.txt"
pushd "%~dp0"
if errorlevel 1 exit /b 92
packaging-test.exe > "%OUT%\client.txt" 2>&1
set "RESULT=%errorlevel%"
popd
echo PACKAGING_EXIT=%RESULT% >> "%OUT%\runtime.txt"
type "%OUT%\runtime.txt"
type "%OUT%\client.txt"
exit /b %RESULT%
"""
    (media / "go.cmd").write_bytes(script.replace("\n", "\r\n").encode("ascii"))
    iso = output / "mode-test.iso"
    run(
        "iso", "/usr/bin/hdiutil", "makehybrid", "-iso", "-joliet",
        "-iso-volume-name", "M1136MODE", "-joliet-volume-name", "M1136MODE",
        "-o", iso, media,
    )

    if any(pin(ROOT / name) != expected for name, expected in sources.items()):
        raise RuntimeError("Source files changed during the build")
    manifest = {
        "sources": sources, "media": {path.name: pin(path) for path in sorted(media.iterdir())},
        "iso": pin(iso), "arch": "x64", "executed": False,
    }
    (output / "build-result.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(iso)


if __name__ == "__main__":
    main()
