/* SPDX-License-Identifier: GPL-2.0-or-later. COM ABI only, no image/device calls. */
#include "image_filter_com_win32.h"
int _fltused=0;
__declspec(dllimport) void *IMF_CALL LoadLibraryW(const uint16_t *);
__declspec(dllimport) void *IMF_CALL GetProcAddress(void *,const char *);
__declspec(dllimport) int IMF_CALL FreeLibrary(void *);
__declspec(dllimport) void IMF_CALL ExitProcess(uint32_t);
__declspec(dllimport) void *IMF_CALL GetStdHandle(uint32_t);
__declspec(dllimport) int IMF_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
typedef int32_t (IMF_CALL *get_entry)(const struct ifc_guid *,const struct ifc_guid *,void **);
typedef int32_t (IMF_CALL *empty_entry)(void);
static const struct ifc_guid clsid={0xae169625,0x6478,0x4a84,{0xa4,0x25,0x71,0x52,0x16,0x09,0xec,0x5b}};
static const struct ifc_guid factory_iid={1,0,0,{0xc0,0,0,0,0,0,0,0x46}};
static const struct ifc_guid filter_iid={0xa8a79ffa,0x450b,0x41f1,{0x8f,0x87,0x84,0x9c,0xcd,0x94,0xeb,0xf6}};
static const struct ifc_guid callback_iid={0x27d4eaaf,0x28a6,0x4ca5,{0x9a,0xab,0xe6,0x78,0x16,0x8b,0x95,0x27}};
static const struct ifc_guid unknown_iid={0,0,0,{0xc0,0,0,0,0,0,0,0x46}};
void ifw_probe_main(void) {
    void *module=LoadLibraryW(L"m1136_image_filter_partial.dll");if(!module) {ExitProcess(2);return;}
    get_entry get=(get_entry)GetProcAddress(module,"DllGetClassObject");empty_entry unload=(empty_entry)GetProcAddress(module,"DllCanUnloadNow");
    empty_entry reg=(empty_entry)GetProcAddress(module,"DllRegisterServer"),unreg=(empty_entry)GetProcAddress(module,"DllUnregisterServer");
    int pass=get && unload && reg && unreg;struct ifc_factory *factory=NULL;struct ifc_filter *filter=NULL;struct ifc_callback *callback=NULL;void *identity=NULL;
    if(pass) {
        pass=unload()==0 && reg()==0 && unreg()==0;
        pass=pass && get(&unknown_iid,&factory_iid,&identity)==IFC_NOCLASS && !identity;
        pass=pass && get(&clsid,&factory_iid,(void **)&factory)==0 && factory && unload()==1;
        if(factory) {
            pass=pass && factory->vt->create(factory,NULL,&filter_iid,(void **)&filter)==0 && filter;
            if(filter) {
                struct ifc_rect extent={0,0,3,2};pass=pass && filter->vt->initialize(filter,NULL,NULL)==IMF_INVALIDARG;
                pass=pass && filter->vt->set_callback(filter,NULL)==0 && filter->vt->apply(filter,NULL)==IMF_INVALIDARG;
                pass=pass && filter->vt->preview(filter,0,NULL,extent,NULL)==IMF_INVALIDARG;
                pass=pass && filter->vt->unknown.query(filter,&callback_iid,(void **)&callback)==0 && callback;
                if(callback) {
                    pass=pass && callback->vt->unknown.query(callback,&unknown_iid,&identity)==0 && identity==filter;
                    if(identity)pass=filter->vt->unknown.release(identity)==2 && pass;
                    pass=callback->vt->unknown.release(callback)==1 && pass;
                }
                pass=filter->vt->unknown.release(filter)==0 && pass;
            }
            pass=factory->vt->unknown.release(factory)==1 && pass;
        }
        pass=pass && unload()==0;
    }
    if(!FreeLibrary(module)) {ExitProcess(3);return;}
    if(!pass) {ExitProcess(1);return;}
    const char text[]="{\"result\":\"passed\",\"profile\":\"partial-default-image-filter-COM-ABI\"}\r\n";uint32_t done=0;
    if(!WriteFile(GetStdHandle((uint32_t)-11),text,sizeof(text)-1,&done,NULL) || done!=sizeof(text)-1) {ExitProcess(4);return;}ExitProcess(0);
}
