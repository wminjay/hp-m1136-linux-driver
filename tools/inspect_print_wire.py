#!/usr/bin/env python3
"""Static PE inspection and exact public-source reference harness generation.
Never imports/executes a vendor DLL. HPLIP functions run only against memory.
"""
import hashlib
import json
from pathlib import Path
import capstone
import pefile
ROOT=Path(__file__).resolve().parents[1]
HP=ROOT/'analysis/reference-source/hplip-3.22.10+dfsg0'
SD=ROOT/'extracted/drv32/HPM1210SD.DLL'
GC=ROOT/'extracted/drv32/HPM1210GC.dll'


def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect():
    pe=pefile.PE(str(SD)); imports={entry.dll.decode():[x.name.decode() for x in entry.imports if x.name] for entry in pe.DIRECTORY_ENTRY_IMPORT}
    assert all(n in imports['HPM1210GC.dll'] for n in ('JBIG_Start','JBIG_Write','JBIG_End'))
    gc=pefile.PE(str(GC)); exports={s.name.decode():gc.OPTIONAL_HEADER.ImageBase+s.address for s in gc.DIRECTORY_ENTRY_EXPORT.symbols if s.name}
    expected={'JBIG_StartEx':0x1008f4da,'JBIG_Start':0x1008f8cd,'JBIG_Write':0x1008f738,'JBIG_End':0x1008f888}
    assert all(exports[n]==v for n,v in expected.items())
    code=pe.get_data(0xec60,0x27d); md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
    ins={i.address:(i.mnemonic,i.op_str,i.bytes.hex()) for i in md.disasm(code,0x1000ec60)}
    checks={0x1000ed38:('call','0x1000e9c0'),0x1000eddf:('cmp','eax, 0x7ffffff'),
            0x1000ee50:('cmp','ebp, 0xe'),0x1000ee69:('mov','eax, dword ptr [esp + 0x14]'),
            0x1000ee5a:('mov','ebp, dword ptr [esp + 0xa0]'),0x1000ee8d:('push','0x5a5a'),0x1000eeda:('ret','0x14')}
    for addr,expected_ins in checks.items(): assert ins[addr][:2]==expected_ins,(hex(addr),ins[addr])
    models=(HP/'data/models/models.dat').read_text(); section=models.split('[hp_laserjet_professional_m1136_mfp]\n',1)[1].split('\n[',1)[0]
    assert 'tech-class=LJZjsMono' in section and 'tech-subclass=NoAutoDuplex' in section
    drv=(HP/'prnt/drv/hpcups.drv.in').read_text()
    group=drv.split('///////////////// LJZjsMono with No Auto Duplex and No multiple Trays (for proprietary plugin)',1)[1].split('} // End LJZjsMono with No Auto Duplex',1)[0]
    assert 'Attribute "hpPrinterLanguage" "" "ljzjstream"' in group and 'ModelName "HP LaserJet Professional m1136 MFP"' in group
    factory=(HP/'prnt/hpcups/EncapsulatorFactory.cpp').read_text()
    assert '"ljzjstream"' in factory and 'return new LJZjStream();' in factory
    source=(HP/'prnt/hpcups/LJZjStream.cpp').read_text(); mode=(HP/'prnt/hpcups/ModeJbig.cpp').read_text()
    assert 'dwTotal / 65536' in source and 'iTotalSize % 16' in source
    assert 'hp_encode_bits_to_jbig' in mode and 'load_plugin_library' in mode
    files=[SD,GC,HP/'data/models/models.dat',HP/'prnt/drv/hpcups.drv.in']+[HP/'prnt/hpcups'/f for f in ('LJZjStream.cpp','ModeJbig.cpp','CommonDefinitions.h','Utils.cpp','EncapsulatorFactory.cpp')]
    files += [ROOT/'analysis/full-driver/decompiled'/group/'pseudocode.c' for group in ('HPM1210SD.DLL-14c-54d1114392','HPM1210GC.dll-14c-346efc7fba')]
    return {'reference_hashes':{str(p.relative_to(ROOT)):digest(p) for p in files},
            'windows_jbig_import_dll':'HPM1210GC.dll','windows_jbig_exports':{k:hex(v) for k,v in expected.items()},
            'windows_instruction_checks':{hex(a):ins[a] for a in checks},
            'windows_write_chunk_abi':'ECX this + five stack arguments, ret 0x14; original pseudocode prototype is not trusted',
            'type14_warning':'Header third DWORD is data length, not ordinary item count; new numeric profile rejects it',
            'hplip_mono_profile':{'bih_bytes':20,'hid_full_bytes':65536,'tail_alignment':16,'exact_multiple_empty_tail':True},
            'windows_dll_executed':False,'jbig_compressor_implemented':False,'physical_print_verified':False}


def reference_cpp():
    utils=(HP/'prnt/hpcups/Utils.cpp').read_text(); source=(HP/'prnt/hpcups/LJZjStream.cpp').read_text()
    definitions=(HP/'prnt/hpcups/CommonDefinitions.h').read_text()
    helpers=utils[utils.index('int SendChunkHeader ('):utils.index('int SendIntItem (')]
    enums=definitions[definitions.index('typedef enum\n{\n    ZJT_START_DOC,'):definitions.index('// very frequently used')]
    page=source[source.index('DRIVER_ERROR LJZjStream::StartPage ('):source.index('DRIVER_ERROR LJZjStream::sendBlankBands()')]
    encap=source[source.index('DRIVER_ERROR    LJZjStream::Encapsulate ('):source.index('DRIVER_ERROR LJZjStream::encapsulateColor2 (')]
    # Keep original notices. Only includes and a recording environment are substituted.
    notice=utils[:utils.index('#include')]+source[:source.index('#include')]
    harness=r'''
#include <cstdint>
#include <cstring>
#include <iostream>
#include <iomanip>
#include <vector>
#include <stdexcept>
using BYTE=unsigned char; using DWORD=uint32_t; using WORD=unsigned short;
using DRIVER_ERROR=int;
constexpr int NO_ERROR=0,DUPLEXMODE_NONE=0,DUPLEXMODE_BOOK=1,COLORTYPE_COLOR=0;
#define ERRCHECK if(err!=NO_ERROR) return err
'''+enums+helpers+r'''
struct JobAttributes { const char* printer_platform="ljzjsmono"; int printer_platform_version=0,color_mode=1,e_duplex_mode=0; uint32_t media_source=0; };
struct Media { int printable_width=0,printable_height=0; uint32_t pcl_id=0; };
struct Quality { int horizontal_resolution=0,vertical_resolution=0,print_quality=0; uint32_t media_type=0; };
struct RASTERDATA { BYTE* rasterdata[1]; int rastersize[1]; };
class LJZjStream {
public:
 JobAttributes job; Media media; Quality quality;
 JobAttributes* m_pJA=&job; Media* m_pMA=&media; Quality* m_pQA=&quality;
 int m_iPlaneNumber=0,m_iCurRaster=0,m_iPlanes=1,m_iBpp=1;
 std::vector<BYTE> output;
 DRIVER_ERROR sendBuffer(const BYTE* p,int n) { if(n<0) throw std::runtime_error("negative size"); output.insert(output.end(),p,p+n); return 0; }
 DRIVER_ERROR Cleanup() { return 0; }
 DRIVER_ERROR StartPage_ljzjcolor2(JobAttributes*) { throw std::runtime_error("unsupported color"); }
 DRIVER_ERROR encapsulateColor(RASTERDATA*) { throw std::runtime_error("unsupported color"); }
 DRIVER_ERROR StartPage(JobAttributes*);
 DRIVER_ERROR Encapsulate(RASTERDATA*,bool);
};
'''+page+encap+r'''
void hex(const BYTE* p,size_t n) { for(size_t i=0;i<n;i++) std::cout<<std::hex<<std::setw(2)<<std::setfill('0')<<unsigned(p[i]); std::cout<<'\n'; }
int main() {
 char op;
 while(std::cin>>op) {
  std::cin>>std::dec;
  if(op=='H') { uint32_t size,kind,count; std::cin>>size>>kind>>count; BYTE b[16]; SendChunkHeader(b,size,kind,count); hex(b,16); }
  else if(op=='I') { uint32_t id,value; std::cin>>id>>value; BYTE b[12]; SendItem(b,1,WORD(id),value); hex(b,12); }
  else if(op=='B') { unsigned n; std::cin>>n; if(n>131072) return 2; std::vector<BYTE> b(20+n); for(unsigned i=0;i<20;i++) b[i]=i; for(unsigned i=0;i<n;i++) b[20+i]=(i*37+11)&255;
   LJZjStream s; RASTERDATA raster={{b.data()},{int(b.size())}}; if(s.Encapsulate(&raster,true)) return 3; hex(s.output.data(),s.output.size()); }
  else if(op=='P') { LJZjStream s; int toner; std::cin>>s.media.printable_width>>s.media.printable_height>>s.quality.horizontal_resolution>>s.quality.vertical_resolution>>s.media.pcl_id>>s.job.media_source>>s.quality.media_type>>toner;
   s.quality.print_quality=toner ? -1:0; if(s.StartPage(&s.job)) return 4; hex(s.output.data(),s.output.size()); }
  else return 5;
  if(!std::cin) return 6;
 }
}
'''
    return notice+harness


if __name__=='__main__': print(json.dumps(inspect(),indent=2))
