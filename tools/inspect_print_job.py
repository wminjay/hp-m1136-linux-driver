#!/usr/bin/env python3
"""Static Windows BIH checks + exact public mono job function extraction."""
from pathlib import Path
import json
import capstone
import pefile
from inspect_print_wire import ROOT,HP,SD,digest


def function(source,signature):
    start=source.index(signature);opening=source.index('{',start);depth=1;end=opening+1
    while depth:
        depth+=(source[end]=='{')-(source[end]=='}');end+=1
    return source[start:end]+'\n'


def inspect():
    pe=pefile.PE(str(SD));md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
    ins={i.address:(i.mnemonic,i.op_str,i.bytes.hex()) for i in md.disasm(pe.get_data(0x175a0,0x1df),0x100175a0)}
    expected={0x10017754:('mov','dword ptr [esi + 0x54], 0x80'),0x10017761:('mov','byte ptr [esi + 0x5a], 3'),0x10017765:('mov','byte ptr [esi + 0x5b], 0x5c')}
    for address,value in expected.items():assert ins[address][:2]==value
    enc=(HP/'prnt/hpcups/Encapsulator.h').read_text();zjh=(HP/'prnt/hpcups/LJZjStream.h').read_text()
    assert 'virtual bool jobAttrPJLAllowed() {return false;}' in enc and 'jobAttrPJLAllowed' not in zjh
    src=(HP/'prnt/hpcups/LJZjStream.cpp').read_text();end=function(src,'DRIVER_ERROR LJZjStream::EndJob()')
    assert 'ZJT_END_DOC' in end and 'UEL' not in end and 'PJL' not in end
    files=[SD,ROOT/'analysis/full-driver/decompiled/HPM1210SD.DLL-14c-54d1114392/pseudocode.c']+[HP/'prnt/hpcups'/n for n in ('Encapsulator.cpp','Encapsulator.h','LJZjStream.cpp','LJZjStream.h','PrinterCommands.h','Job.cpp','Utils.cpp','CommonDefinitions.h')]
    return {'reference_hashes':{str(p.relative_to(ROOT)):digest(p) for p in files},'windows_constructor_instructions':{hex(k):ins[k] for k in expected},
      'constructor_fields':{'l0':128,'order':3,'options':92},'constructor_not_proof_of_final_device_configuration':True,
      'hplip_job_path':'Reset + UEL + ENTER LANGUAGE=ZJS LF + JZJZ + START_DOC + pages + END_DOC; no metadata/EOJ suffix',
      'windows_dll_or_hp_plugin_executed':False,'independent_hardware_verified':False}


def reference_cpp():
    enc=(HP/'prnt/hpcups/Encapsulator.cpp').read_text();src=(HP/'prnt/hpcups/LJZjStream.cpp').read_text()
    util=(HP/'prnt/hpcups/Utils.cpp').read_text();defs=(HP/'prnt/hpcups/CommonDefinitions.h').read_text();commands=(HP/'prnt/hpcups/PrinterCommands.h').read_text()
    notice=''.join(s[:s.index('#include')] for s in (enc,src,util))
    enums=defs[defs.index('typedef enum\n{\n    ZJT_START_DOC,'):defs.index('// very frequently used')]
    helpers=util[util.index('int SendChunkHeader ('):util.index('int SendIntItem (')]
    methods='\n'.join(function(enc,s) for s in ('DRIVER_ERROR Encapsulator::StartJob(', 'DRIVER_ERROR Encapsulator::Send(',
        'void Encapsulator::addToHeader(const BYTE', 'void Encapsulator::addToHeader(const char', 'DRIVER_ERROR Encapsulator::sendBuffer(', 'DRIVER_ERROR Encapsulator::Cleanup()'))
    methods+='\n'+'\n'.join(function(src,s) for s in ('DRIVER_ERROR LJZjStream::addJobSettings()', 'DRIVER_ERROR LJZjStream::StartPage (',
        'DRIVER_ERROR    LJZjStream::Encapsulate (','DRIVER_ERROR LJZjStream::FormFeed ()','DRIVER_ERROR LJZjStream::EndJob()'))
    constants='\n'.join(line for line in commands.splitlines() if line.startswith(('const BYTE UEL[','const BYTE Reset[')))
    return notice+r'''
#include <cstdint>
#include <cstring>
#include <cstdarg>
#include <cstdio>
#include <ctime>
#include <iostream>
#include <iomanip>
#include <vector>
#include <string>
#include <stdexcept>
extern "C" {
#include "jbig.h"
}
using BYTE=unsigned char;using DWORD=uint32_t;using WORD=unsigned short;using DRIVER_ERROR=int;
constexpr int NO_ERROR=0,ALLOCMEM_ERROR=1,DUPLEXMODE_NONE=0,DUPLEXMODE_BOOK=1,COLORTYPE_COLOR=0,PCL_BUFFER_SIZE=8192;
#define ERRCHECK if(err!=NO_ERROR) return err
'''+enums+helpers+constants+r'''
struct Media { int printable_width=0,printable_height=0;uint32_t pcl_id=0; };
struct Quality { int horizontal_resolution=0,vertical_resolution=0,print_quality=0;uint32_t media_type=0; };
struct JobAttributes {
 Media media_attributes;Quality quality_attributes;
 const char* printer_platform="ljzjstream";int printer_platform_version=0,color_mode=1,e_duplex_mode=0;uint32_t media_source=0;
 const char *job_start_time="",*job_title="",*printer_name="",*os_name="",*driver_name="",*driver_version="",*user_name="",*host_name="",*domain_name="",*uuid="";
};
struct SystemServices {
 std::vector<BYTE> output;
 int Send(const BYTE* p,int n) { if(n<0||output.size()+n>16*1024*1024) throw std::runtime_error("reference job budget");output.insert(output.end(),p,p+n);return 0; }
};
class Encapsulator {
public:
 SystemServices* m_pSystemServices=nullptr;JobAttributes* m_pJA=nullptr;Media* m_pMA=nullptr;Quality* m_pQA=nullptr;
 BYTE* pcl_buffer=nullptr;BYTE* cur_pcl_buffer_ptr=nullptr;int cur_pcl_buffer_size=0;
 virtual ~Encapsulator() { delete[] pcl_buffer; }
 virtual bool jobAttrPJLAllowed() {return false;}
 virtual DRIVER_ERROR addJobSettings()=0;virtual DRIVER_ERROR EndJob()=0;
 DRIVER_ERROR StartJob(SystemServices*,JobAttributes*);DRIVER_ERROR Send(const BYTE*,int);
 void addToHeader(const BYTE*,int);void addToHeader(const char*,...);
 DRIVER_ERROR sendBuffer(const BYTE*,int);DRIVER_ERROR Cleanup();
};
struct RASTERDATA { BYTE* rasterdata[1];int rastersize[1]; };
class LJZjStream:public Encapsulator {
public:
 int m_iPlanes=1,m_iBpp=1,m_iPlaneNumber=0,m_iCurRaster=0;
 DRIVER_ERROR addJobSettings() override;DRIVER_ERROR StartPage(JobAttributes*);
 DRIVER_ERROR Encapsulate(RASTERDATA*,bool);DRIVER_ERROR FormFeed();DRIVER_ERROR EndJob() override;
 DRIVER_ERROR StartPage_ljzjcolor2(JobAttributes*) { throw std::runtime_error("color unsupported"); }
 DRIVER_ERROR encapsulateColor(RASTERDATA*) { throw std::runtime_error("color unsupported"); }
 DRIVER_ERROR sendBlankBands() { if(strcmp(m_pJA->printer_platform,"ljzjscolor")==0) throw std::runtime_error("color unsupported");return 0; }
};
'''+methods+r'''
std::vector<BYTE> readhex() {
 std::string s;std::cin>>s;if(!std::cin||s.size()%2||s.size()>32*1024*1024) throw std::runtime_error("hex extent");
 std::vector<BYTE> b;for(size_t i=0;i<s.size();i+=2) {
  auto nib=[](char c)->int { if(c>='0'&&c<='9')return c-'0';if(c>='a'&&c<='f')return c-'a'+10;throw std::runtime_error("hex digit"); };
  b.push_back((nib(s[i])<<4)|nib(s[i+1]));
 }return b;
}
void hex(const std::vector<BYTE>& b) { for(BYTE v:b)std::cout<<std::hex<<std::setw(2)<<std::setfill('0')<<unsigned(v);std::cout<<'\n'; }
void limits(unsigned w,unsigned h,unsigned l,unsigned mode) { if(!w||!h||w>65535||h>65535||uint64_t(w)*h>64*1024*1024||!l||l>65535||mode>1)throw std::runtime_error("geometry/profile"); }
void collect(unsigned char* p,size_t n,void* ctx) { auto& b=*static_cast<std::vector<BYTE>*>(ctx);if(n>16*1024*1024-b.size())throw std::runtime_error("codec budget");b.insert(b.end(),p,p+n); }
std::vector<BYTE> compress(unsigned w,unsigned h,unsigned l,unsigned mode,std::vector<BYTE>& raw) {
 limits(w,h,l,mode);size_t stride=(w+7)/8;if(raw.size()!=stride*h)throw std::runtime_error("raster extent");
 if(w%8) for(unsigned y=0;y<h;y++)if(raw[(y+1)*stride-1]&((1<<(8-w%8))-1))throw std::runtime_error("tail bits");
 std::vector<BYTE> out;unsigned char* planes[]={raw.data()};jbg_enc_state state;
 jbg_enc_init(&state,w,h,1,planes,collect,&out);jbg_enc_options(&state,mode?3:0,mode?0x5c:0,l,0,0);jbg_enc_out(&state);jbg_enc_free(&state);return out;
}
int main() { try {
 char op;std::cin>>op;
 if(op=='E'||op=='D') {
  unsigned w,h,l,mode;std::cin>>w>>h>>l>>mode;limits(w,h,l,mode);auto raw=readhex();
  if(op=='E')hex(compress(w,h,l,mode,raw));
  else {
   if(raw.size()<22||raw[0]||raw[1]||raw[2]!=1||raw[3]||raw[16]||raw[17]||raw[18]!=(mode?3:0)||raw[19]!=(mode?0x5c:0))throw std::runtime_error("decode BIH profile");
   auto word=[&](int i)->uint32_t { return uint32_t(raw[i])<<24|uint32_t(raw[i+1])<<16|uint32_t(raw[i+2])<<8|raw[i+3]; };
   if(word(4)!=w||word(8)!=h||word(12)!=l)throw std::runtime_error("decode BIH dimensions");
   jbg_dec_state state;size_t used=0;jbg_dec_init(&state);jbg_dec_maxsize(&state,w,h);state.maxmem=32*1024*1024;
   int rc=jbg_dec_in(&state,raw.data(),raw.size(),&used);
   bool ok=rc==JBG_EOK&&used==raw.size()&&jbg_dec_getwidth(&state)==w&&jbg_dec_getheight(&state)==h&&jbg_dec_getplanes(&state)==1&&jbg_dec_getsize(&state)==size_t((w+7)/8)*h;
   if(!ok) {jbg_dec_free(&state);throw std::runtime_error("decode incomplete");}
   auto p=jbg_dec_getimage(&state,0);std::vector<BYTE> decoded(p,p+jbg_dec_getsize(&state));jbg_dec_free(&state);hex(decoded);
  }
 } else if(op=='J') {
  unsigned pages;std::cin>>pages;if(!pages||pages>32)throw std::runtime_error("pages");
  SystemServices sink;LJZjStream stream;JobAttributes job;stream.StartJob(&sink,&job);
  uint64_t pixels=0;
  for(unsigned i=0;i<pages;i++) {
   unsigned l,mode;int toner;
   std::cin>>job.media_attributes.printable_width>>job.media_attributes.printable_height>>job.quality_attributes.horizontal_resolution>>job.quality_attributes.vertical_resolution>>job.media_attributes.pcl_id>>job.media_source>>job.quality_attributes.media_type>>toner>>l>>mode;
   job.quality_attributes.print_quality=toner?-1:0;
   unsigned w=unsigned((job.media_attributes.printable_width+31)/32)*32,h=unsigned(job.media_attributes.printable_height);
   limits(w,h,l,mode);pixels+=uint64_t(w)*h;if(pixels>64*1024*1024)throw std::runtime_error("job pixels");
   auto raw=readhex();auto encoded=compress(w,h,l,mode,raw);
   stream.StartPage(&job);RASTERDATA raster={{encoded.data()},{int(encoded.size())}};
   stream.Encapsulate(&raster,true);stream.Cleanup();stream.FormFeed();
  }
  Encapsulator* polymorphic=&stream;polymorphic->EndJob();hex(sink.output);
 } else throw std::runtime_error("operation");
 if(!std::cin)throw std::runtime_error("input");std::string extra;if(std::cin>>extra)throw std::runtime_error("trailing input");
 return 0;
 }catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
'''


if __name__=='__main__':print(json.dumps(inspect(),indent=2))
