"""Check private CPSUI structure mirrors against the Windows SDK."""
import argparse
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STRUCTURES = {
    "pui_document": ("DOCUMENTPROPERTYHEADER", "size:cbSize reserved:Reserved printer:hPrinter name:pszPrinterName input:pdmIn output:pdmOut output_bytes:cbOut mode:fMode"),
    "pui_info": ("PROPSHEETUI_INFO", "size:cbSize version:Version flags:Flags reason:Reason sheet:hComPropSheet compose:pfnComPropSheet init:lParamInit data:UserData result:Result"),
    "pui_header": ("PROPSHEETUI_INFO_HEADER", "size:cbSize flags:Flags title:pTitle parent:hWndParent instance:hInst icon:IconID"),
    "pui_result": ("SETRESULT_INFO", "size:cbSize reserved:wReserved page:hSetResult result:Result"),
    "pui_choice": ("OPTPARAM", "size:cbSize flags:Flags style:Style name:pData icon:IconID parameter:lParam reserved:dwReserved"),
    "pui_type": ("OPTTYPE", "size:cbSize kind:Type flags:Flags count:Count first_control:BegCtrlID choices:pOptParam style:Style reserved_words:wReserved reserved:dwReserved"),
    "pui_option": ("OPTITEM", "size:cbSize level:Level page_index:DlgPageIdx flags:Flags data:UserData name:pName selected:Sel extended:pExtChkBox type:pOptType help:HelpIndex public_id:DMPubID item_id:UserItemID reserved_word:wReserved extension:pOIExt reserved:dwReserved"),
    "pui_callback": ("CPSUICBPARAM", "size:cbSize reason:Reason window:hDlg items:pOptItem count:cOptItem flags:Flags current:pCurItem old:OldSel data:UserData result:Result"),
    "pui_page": ("COMPROPSHEETUI", "size:cbSize flags:Flags instance:hInstCaller caller:pCallerName data:UserData help_file:pHelpFile callback:pfnCallBack items:pOptItem pages:pDlgPage count:cOptItem page_count:cDlgPage icon:IconID name:pOptItemName caller_version:CallerVersion item_version:OptItemVersion reserved:dwReserved"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("output", "clang", "sdk", "crt"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir()
    names = ("DrvDocumentPropertySheets", "DrvDocumentEvent", "DrvDocumentProperties",
             "DrvPrinterEvent", "DrvConvertDevMode", "DrvDeviceCapabilities")
    lines = ["#include <Windows.h>", "#include <winddiui.h>", "#include <stddef.h>"]
    lines += [f"#define {name} private_{name}" for name in names]
    lines += ["#include \"print_document_ui_win32.h\""]
    assertions = []
    for own, (sdk, fields) in STRUCTURES.items():
        assertions += [f"sizeof(struct {own}) == sizeof({sdk})",
                       f"_Alignof(struct {own}) == _Alignof({sdk})"]
        for pair in fields.split():
            field, public = pair.split(":")
            assertions.append(f"offsetof(struct {own}, {field}) == offsetof({sdk}, {public})")
    lines += [f'_Static_assert({expr}, "{expr}");' for expr in assertions]
    source = output / "abi.c"
    source.write_text("\n".join(lines) + "\n")
    for target in ("i686", "x86_64"):
        subprocess.run([
            args.clang.absolute(), "--target=" + target + "-pc-windows-msvc",
            "-std=c11", "-ffreestanding", "-fms-extensions", "-Werror",
            "-Wno-pragma-pack", "-Wno-nonportable-include-path", "-Wno-gnu-folding-constant",
            "-Wno-missing-prototype-for-cc", "-DUNICODE", "-D_UNICODE", "-DUSERMODE_DRIVER",
            "-isystem", args.crt, "-isystem", args.sdk / "um", "-isystem", args.sdk / "shared",
            "-I", ROOT / "driver_reimplementation/native", "-c", source,
            "-o", output / (target + ".obj"),
        ], check=True)
        print(f"{target}: {len(assertions)} SDK assertions passed")


if __name__ == "__main__":
    main()
