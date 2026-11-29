"""Compile public SDK vs independent structure assertions for both Windows ABIs."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
FIELDS={
    ('pd_point','POINTL'):'x y',('pd_size','SIZEL'):'cx cy',
    ('pd_logfont','LOGFONTW'):'lfHeight lfWidth lfEscapement lfOrientation lfWeight lfItalic lfUnderline lfStrikeOut lfCharSet lfOutPrecision lfClipPrecision lfQuality lfPitchAndFamily lfFaceName',
    ('pd_devinfo','DEVINFO'):'flGraphicsCaps lfDefaultFont lfAnsiVarFont lfAnsiFixFont cFonts iDitherFormat cxDither cyDither hpalDefault flGraphicsCaps2',
    ('pd_gdiinfo','GDIINFO'):'''ulVersion ulTechnology ulHorzSize ulVertSize ulHorzRes ulVertRes cBitsPixel cPlanes ulNumColors flRaster ulLogPixelsX ulLogPixelsY flTextCaps ulDACRed ulDACGreen ulDACBlue ulAspectX ulAspectY ulAspectXY xStyleStep yStyleStep denStyleStep ptlPhysOffset szlPhysSize ulNumPalReg ciDevice ulDevicePelsDPI ulPrimaryOrder ulHTPatternSize ulHTOutputFormat flHTFlags ulVRefresh ulBltAlignment ulPanningHorzRes ulPanningVertRes xPanningAlignment yPanningAlignment cxHTPat cyHTPat pHTPatA pHTPatB pHTPatC flShadeBlend ulPhysicalPixelCharacteristics ulPhysicalPixelGamma''',
    ('pd_surface','SURFOBJ'):'dhsurf hsurf dhpdev hdev sizlBitmap cjBits pvBits pvScan0 lDelta iUniq iBitmapFormat iType fjBitmap',
    ('pd_drvfn','DRVFN'):'iFunc pfn',('pd_enable_data','DRVENABLEDATA'):'iDriverVersion c pdrvfn'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--clang',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(exist_ok=False);sdk=HERE.parent/'print-ddi-device/sdk-headers'
    source=['#include <Windows.h>','#include <winddi.h>','#include <stddef.h>']
    names=('DrvEnableDriver','DrvDisableDriver','DrvQueryDriverInfo','DrvEnablePDEV','DrvCompletePDEV','DrvDisablePDEV','DrvResetPDEV','DrvEnableSurface','DrvDisableSurface','DrvStartDoc','DrvEndDoc','DrvStartPage','DrvSendPage')
    source.extend('#define '+n+' pd_abi_'+n for n in names);source.append('#include "print_ddi.h"');count=0
    for (own,public),fields in FIELDS.items():
        for expression in ('sizeof(struct '+own+')==sizeof('+public+')','_Alignof(struct '+own+')==_Alignof('+public+')'):
            source.append('_Static_assert('+expression+',"'+own+' size/alignment");');count+=1
        for field in fields.split():
            source.append('_Static_assert(offsetof(struct '+own+','+field+')==offsetof('+public+','+field+'),"'+own+'.'+field+'");');count+=1
            source.append('_Static_assert(sizeof(((struct '+own+'*)0)->'+field+')==sizeof((('+public+'*)0)->'+field+'),"'+own+'.'+field+' size");');count+=1
    (out/'abi.c').write_text('\n'.join(source)+'\n');records=[]
    for arch,target in (('x86','i686'),('x64','x86_64')):
        cmd=[str(a.clang),'--target='+target+'-pc-windows-msvc','-std=c11','-ffreestanding','-fms-extensions','-Werror','-Wno-pragma-pack','-Wno-nonportable-include-path','-Wno-gnu-folding-constant','-Wno-missing-prototype-for-cc','-DUNICODE','-D_UNICODE','-DUSERMODE_DRIVER',
             '-isystem',str(ROOT/'toolchain/windows-driver-lab/wdk-19041.5738/c/Include/10.0.19041.0/km/crt'),
             *[value for d in ('um','shared') for value in ('-isystem',str(sdk/d))],'-I'+str(ROOT/'driver_reimplementation/native'),'-c',str(out/'abi.c'),'-o',str(out/(arch+'.obj'))]
        r=subprocess.run(cmd,capture_output=True,timeout=90);(out/(arch+'.stdout')).write_bytes(r.stdout);(out/(arch+'.stderr')).write_bytes(r.stderr)
        records.append(dict(arch=arch,argv=cmd,exit=r.returncode));(out/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        assert not r.returncode,r.stderr.decode(errors='replace')
    result=dict(result='passed-public-SDK-ABI',assertions_per_arch=count,architectures=['x86','x64'],
        header_sha256=hashlib.sha256((ROOT/'driver_reimplementation/native/print_ddi.h').read_bytes()).hexdigest(),
        SDK_winddi_sha256=hashlib.sha256((sdk/'um/winddi.h').read_bytes()).hexdigest())
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
