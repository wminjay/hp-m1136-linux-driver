"""Execute the new import-free component's x86/x64 PE instructions and ABI.

These are private component DLLs, not a Windows runtime or bound frontend.
"""
from pathlib import Path
import datetime
import hashlib
import importlib.util
import json
import secrets
import struct
import subprocess
import sys
import pefile
from unicorn import x86_const as X

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from test_scan_image_edits import corpus, scroll_corpus

LIBS = "/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib"
NAMES = ("sie_get", "sie_set", "sie_scroll", "sil_initialize", "sil_add", "sil_select")
SOURCES = ("scan_image_edits.c", "scan_image_edits.h", "scan_image_list.c", "scan_image_list.h",
           "scan_edit_order.h", "twain_core.h")


def pin(raw):
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


def packed(records):
    return struct.pack("<I", len(records))+b"".join(struct.pack("<Ii", *r) for r in records)+bytes((32-len(records))*8)


def main():
    work = HERE/("PE-"+datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(3))
    work.mkdir(mode=0o700)
    spec = importlib.util.spec_from_file_location("image_edits_cpu", HERE.parent/"palette-quantize/cpu_indexed.py")
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    cases = json.loads((HERE/"cases.json").read_bytes())
    selections = json.loads((HERE/"selection.json").read_bytes())
    gold = (HERE/"original-vectors.bin").read_bytes()
    commands, results, pins = [], [], {}
    fixture = ('#include "scan_image_edits.h"\nuint16_t sie_info(uint32_t *o){'
               'o[0]=sizeof(struct te_list);o[1]=sizeof(struct sil_list);'
               'o[2]=offsetof(struct sil_list,current);return 0;}\n')

    def run(label, args, folder, env=None):
        r = subprocess.run(args, cwd=folder, env=env, capture_output=True, timeout=120)
        for name in ("stdout", "stderr"):
            (folder/(label+"."+name)).write_bytes(getattr(r, name))
        commands.append(dict(label=label, argv=args, wait=r.returncode))
        assert not r.returncode and not r.stderr, (label, r.stderr.decode())

    for arch in ("x86", "x64"):
        folder = work/arch
        folder.mkdir(mode=0o700)
        x86 = arch == "x86"
        for name in SOURCES:
            raw = (ROOT/"driver_reimplementation/native"/name).read_bytes()
            (folder/name).write_bytes(raw)
            pins["driver_reimplementation/native/"+name] = pin(raw)["sha256"]
        (folder/"fixture.c").write_text(fixture)
        flags = ["/opt/homebrew/Cellar/llvm/20.1.2/bin/clang",
                 "--target="+("i686-pc-windows-msvc" if x86 else "x86_64-pc-windows-msvc"),
                 "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", "-ffreestanding", "-fno-builtin",
                 "-fno-stack-protector", "-fno-ident", *( ["-mno-sse", "-mno-sse2"] if x86 else []), "-c"]
        for stem in ("scan_image_edits", "scan_image_list", "fixture"):
            run("compile-"+stem, flags+[stem+".c", "-o", stem+".obj"], folder)
        (folder/"exports.def").write_text("LIBRARY m1136_image_edits_private\nEXPORTS\n"+
                                        "".join("    "+n+"\n" for n in (*NAMES, "sie_info")))
        run("link", ["/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link", "/dll", "/noentry", "/nodefaultlib",
                     "/machine:"+arch, "/subsystem:windows,"+("5.01" if x86 else "6.00"),
                     "/dynamicbase", "/nxcompat", "/Brepro", "/opt:ref", "/opt:icf", "/def:exports.def",
                     "/out:image_edits_private.dll", "/implib:image_edits_private.lib",
                     "scan_image_edits.obj", "scan_image_list.obj", "fixture.obj"], folder,
            {"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C", "DYLD_LIBRARY_PATH": LIBS})
        path = folder/"image_edits_private.dll"
        assert not getattr(pefile.PE(data=path.read_bytes()), "DIRECTORY_ENTRY_IMPORT", [])
        cpu = engine.CPU(path, arch)
        m = cpu.mu
        extra = 0 if x86 else 0x123400000000
        if extra:
            m.mem_map(0x20000000+extra, 0x800000)
        banks = [0x20100010+extra+i*1024 for i in range(3)]
        output = 0x20101010+extra
        images, slots, last, changed = (0x20102010+extra, 0x20103010+extra,
                                         0x20104010+extra, 0x20105010+extra)
        calls = 0

        def call(name, args):
            nonlocal calls
            calls += 1
            m.reg_write(X.UC_X86_REG_FPCW, 0x27F)
            m.reg_write(X.UC_X86_REG_MXCSR, 0x1F80)
            result = cpu.call(name, args)
            assert m.reg_read(X.UC_X86_REG_FPCW) == 0x27F and m.reg_read(X.UC_X86_REG_MXCSR) == 0x1F80
            return result

        def seed(ptr, raw):
            m.mem_write(ptr-16, b"\xa5"*16+raw+b"\xa5"*16)

        def check(ptr, raw):
            assert m.mem_read(ptr-16, 16) == b"\xa5"*16
            assert m.mem_read(ptr, len(raw)) == raw
            assert m.mem_read(ptr+len(raw), 16) == b"\xa5"*16

        assert not call("sie_info", [output])
        edit_size, list_size, current_offset = struct.unpack("<3I", m.mem_read(output, 12))
        assert edit_size == 260 and list_size == (20 if x86 else 24)
        vector = bytearray()
        for row in cases:
            for ptr, records in zip(banks, row["records"]):
                seed(ptr, packed(records))
            seed(output, struct.pack("<i", 0))
            selected = 0 if row["current"] < 0 else banks[1+row["current"]]
            args = [banks[0], selected]
            if row["op"]:
                args.extend((row["kind"], row["value"]))
            else:
                args.extend((row["use_selected"], row["kind"], output))
            assert not call("sie_set" if row["op"] else "sie_get", args)
            expected = gold[row["offset"]:row["offset"]+row["bytes"]]
            assert pin(expected)["sha256"] == row["sha256"]
            check(output, expected[:4])
            offset = 4
            for ptr in banks:
                count = struct.unpack_from("<I", expected, offset)[0]
                raw = expected[offset:offset+4+count*8]
                check(ptr, raw+bytes((32-count)*8))
                offset += len(raw)
            assert offset == len(expected)
            vector.extend(expected)
        assert bytes(vector) == corpus()[1]
        scroll_output = bytearray()
        for row in selections:
            seed(images, bytes(list_size))
            seed(slots, bytes((4 if x86 else 8)*2))
            assert not call("sil_initialize", [images, slots, 2])
            assert not call("sil_add", [images, banks[1]])
            assert not call("sil_add", [images, banks[2]])
            assert not call("sil_select", [images, row["current"]])
            seed(last, struct.pack("<i", row["last"]))
            seed(changed, bytes(2))
            if row["same_control"]:
                assert not call("sie_scroll", [images, last, row["code"], row["position"], changed])
            observed = row["observed"]
            check(last, struct.pack("<i", observed["last"]))
            check(changed, struct.pack("<H", len(observed["previews"])))
            assert struct.unpack("<i", m.mem_read(images+current_offset, 4))[0] == observed["current"]
            for ptr, size in ((images, list_size), (slots, (4 if x86 else 8)*2)):
                assert m.mem_read(ptr-16, 16) == m.mem_read(ptr+size, 16) == b"\xa5"*16
            scroll_output.extend(struct.pack("<iiI", observed["current"], observed["last"], len(observed["previews"])))
        assert bytes(scroll_output) == scroll_corpus()[1]
        # Full-width output/list aliases and null selection, with unchanged
        # records/output on rejection. Ordinary capacity cases run on host/Pi.
        for ptr in banks:
            seed(ptr, packed([(2, 17)]))
        seed(output, struct.pack("<i", 99))
        assert call("sie_set", [banks[0], banks[0], 2, 19]) == 10
        assert call("sie_set", [banks[0], banks[0]+4, 2, 19]) == 10
        assert call("sie_get", [banks[0], banks[1], 1, 2, banks[0]]) == 10
        assert call("sie_get", [banks[0], banks[1], 2, 2, output]) == 10
        check(output, struct.pack("<i", 99))
        assert not call("sie_get", [banks[0], 0, 1, 6, output])
        check(output, struct.pack("<i", 100))
        for ptr in banks:
            check(ptr, packed([(2, 17)]))
        (folder/"vectors.bin").write_bytes(vector)
        (folder/"scrolls.bin").write_bytes(scroll_output)
        results.append(dict(arch=arch, DLL=pin(path.read_bytes()), calls=calls,
                            scalar_cases=len(cases), selection_cases=len(selections),
                            vectors=pin(vector), high_pointer_bits=bool(extra),
                            stack_nonvolatile_integer_XMM_FP_and_buffer_guards=True))
    assert all(pin((ROOT/n).read_bytes())["sha256"] == v for n, v in pins.items())
    result = dict(result="PASS-private-image-edit-component-PE-CPU-ABI", rows=results,
                  calls=sum(r["calls"] for r in results), source_pins=pins, commands=commands,
                  Windows_execution=False, bound_frontend_connected=False,
                  original_allocator_or_full_UI_verified=False, driver_complete=False)
    (work/"result.json").write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps({k: v for k, v in result.items() if k not in ("source_pins", "commands", "rows")}, indent=2))
    print(work)


if __name__ == "__main__":
    main()
