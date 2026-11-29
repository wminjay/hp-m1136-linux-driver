/* SPDX-License-Identifier: GPL-2.0-or-later. Direct COM ABI probe, no registration. */
#include "wia_com_win32.h"
#include "wia_formats.h"
#include "wia_capabilities.h"
#include "wia_identity.h"
__declspec(dllimport) void *WA_CALL LoadLibraryW(const uint16_t *);
__declspec(dllimport) void *WA_CALL GetProcAddress(void *,const char *);
__declspec(dllimport) int WA_CALL FreeLibrary(void *);
__declspec(dllimport) void *WA_CALL GetStdHandle(uint32_t);
__declspec(dllimport) int WA_CALL WriteFile(void *,const void *,uint32_t,uint32_t *,void *);
__declspec(dllimport) void WA_CALL ExitProcess(uint32_t);
typedef int32_t (WA_CALL *get_class)(const struct wa_guid *,const struct wa_guid *,void **);
typedef int32_t (WA_CALL *can_unload)(void);
static const struct wa_guid clsid=WC_CLASS_INITIALIZER;
static const struct wa_guid unknown={0,0,0,{0xc0,0,0,0,0,0,0,0x46}};
static const struct wa_guid factory_iid={1,0,0,{0xc0,0,0,0,0,0,0,0x46}};
static const struct wa_guid sti_iid={0x0c9bb460,0x51ac,0x11d0,{0x90,0xea,0,0xaa,0,0x60,0xf8,0x6c}};
static const struct wa_guid wia_iid={0xd8cdee14,0x3c6c,0x11d2,{0x9a,0x35,0,0xc0,0x4f,0xa3,0x61,0x45}};
static int same_guid(const struct wa_guid *a,const struct wa_guid *b) {
    if(!a || !b)return 0;
    const unsigned char *x=(const void *)a,*y=(const void *)b;for(unsigned i=0;i<16;i++)if(x[i]!=y[i])return 0;return 1;
}
static int same_text(const uint16_t *a,const char *b) {if(!a)return 0;unsigned i=0;for(;b[i];i++)if(a[i]!=(unsigned char)b[i])return 0;return !a[i];}
void m1136_wia_com_probe_main(void) {
    const char name[]="m1136_wia2_com_partial.dll";uint16_t path[sizeof(name)];for(unsigned i=0;i<sizeof(name);i++)path[i]=(unsigned char)name[i];
    void *module=LoadLibraryW(path);if(!module) {ExitProcess(2);return;}
    get_class get=(get_class)GetProcAddress(module,"DllGetClassObject");can_unload unload=(can_unload)GetProcAddress(module,"DllCanUnloadNow");
    if(!get || !unload) {FreeLibrary(module);ExitProcess(3);return;}
    struct wc_factory *factory=NULL;struct wc_unknown *identity=NULL;struct wc_sti *sti=NULL;struct wc_wia *wia=NULL;void *queried=NULL;int pass=1;
    pass=unload()==0;
    pass=pass && get(&clsid,&factory_iid,(void **)&factory)==0 && factory;
    if(factory) {
        pass=pass && unload()==1 && factory->vt->lock(factory,1)==0;
        factory->vt->release(factory);factory=NULL;
        pass=pass && unload()==1;
        pass=pass && get(&clsid,&factory_iid,(void **)&factory)==0 && factory;
    }
    if(factory) {
        pass=pass && factory->vt->lock(factory,0)==0 && factory->vt->lock(factory,0)==WA_UNEXPECTED;
        pass=pass && factory->vt->create(factory,NULL,&unknown,(void **)&identity)==0 && identity;
        factory->vt->release(factory);factory=NULL;
    }
    if(identity) {
        pass=pass && unload()==1;
        pass=pass && identity->vt->query(identity,&sti_iid,(void **)&sti)==0 && sti;
        pass=pass && identity->vt->query(identity,&wia_iid,(void **)&wia)==0 && wia;
    }
    if(sti) {
        pass=pass && sti->vt->initialize(sti,NULL,0xffffffffu,NULL)==WA_INVALIDARG;
        pass=pass && sti->vt->query(sti,&unknown,&queried)==0 && queried==identity;
        if(queried)((struct wc_unknown *)queried)->vt->release(queried);
        uint32_t caps[2]={0};pass=pass && sti->vt->capabilities(sti,caps)==0 && caps[0]==0x1000003 && caps[1]==0x13;
    }
    if(wia) {
        struct wa_propspec spec={1,{.id=0x1802}};int32_t error=0x12345678;
        int32_t init_error=0x12345678;
        pass=pass && wia->vt->init_properties(wia,NULL,0,&init_error)==WA_INVALIDARG && init_error==(int32_t)0x8021000b;
        pass=pass && wia->vt->validate(wia,NULL,0,1,&spec,&error)==WA_INVALIDARG && error==0x12345678;
        void *root=(void *)1;struct wc_unknown *inner=(void *)2;
        pass=pass && wia->vt->initialize(wia,NULL,0,NULL,NULL,NULL,NULL,&root,&inner,&error)==WA_INVALIDARG && root==(void *)1 && inner==(void *)2 && error==0x12345678;
        pass=pass && wia->vt->uninitialize(wia,NULL)==WA_INVALIDARG && wia->vt->free_context(wia,0,NULL,&error)==0 && error==0x12345678;
        pass=pass && wia->vt->acquire(wia,NULL,0,NULL,&error)==WA_INVALIDARG && error==0x12345678;
        pass=pass && wia->vt->write_properties(wia,NULL,0,NULL,&error)==WA_INVALIDARG && error==0x12345678;
        pass=pass && wia->vt->delete_item(wia,NULL,0,&error)==WA_INVALIDARG && error==0x12345678;
        int32_t capabilities_count=99;void *capabilities=NULL;
        pass=pass && wia->vt->capabilities(wia,NULL,3,&capabilities_count,&capabilities,&error)==0 && capabilities_count==4 && capabilities && error==0x12345678;
        if(capabilities) {
            struct wcap_info *a=capabilities;
            const struct wa_guid ids[]={
                {0x143e4e83,0x6497,0x11d2,{0xa2,0x31,0,0xc0,0x4f,0xa3,0x18,9}},
                {0xc9859b91,0x4ab2,0x4cd6,{0xa1,0xfc,0x58,0x2e,0xec,0x55,0xe5,0x85}},
                {0xa28bbade,0x64b6,0x11d2,{0xa2,0x31,0,0xc0,0x4f,0xa3,0x18,9}},
                {0x9b26b7b2,0xacad,0x11d2,{0xa0,0x93,0,0xc0,0x4f,0x72,0xdc,0x3c}}};
            const char *names[]={"Device disconnected","WIA item tree updated","Device connected","WIA Synchronize command"};
            for(unsigned i=0;i<4;i++)pass=pass && same_guid(a[i].guid,ids+i) && a[i].flags==(i<3?1u:0u) && same_text(a[i].name,names[i]) && same_text(a[i].icon,i<3?"sti.dll,-1001":"sti.dll,-2000");
            void *commands=NULL;pass=pass && wia->vt->capabilities(wia,NULL,1,&capabilities_count,&commands,&error)==0 && capabilities_count==1 && commands==a+3 && error==0x12345678;
        }
        int32_t count=99;void *formats=NULL;
        pass=pass && wia->vt->formats(wia,NULL,0,&count,&formats,&error)==0 && count==1 && formats && !error;
        if(formats) {
            struct wf_info *info=formats;const struct wa_guid bmp={0xb96b3cab,0x0728,0x11d3,{0x9d,0x7b,0,0,0xf8,0x1e,0xf3,0x2e}};
            const unsigned char *a=(const void *)&info->format,*b=(const void *)&bmp;
            for(unsigned i=0;i<16;i++)pass=pass && a[i]==b[i];
            pass=pass && info->tymed==2;
        }
        wia->vt->release(wia);
    }
    if(sti)sti->vt->release(sti);
    if(identity)identity->vt->release(identity);
    if(unload()!=0) {ExitProcess(7);return;}
    if(!FreeLibrary(module)) {ExitProcess(5);return;}
    if(!pass) {ExitProcess(4);return;}
    const char message[]="{\"result\":\"passed\",\"profile\":\"partial-wia-com-abi\"}\r\n";uint32_t written=0;
    if(!WriteFile(GetStdHandle((uint32_t)-11),message,sizeof(message)-1,&written,NULL) || written!=sizeof(message)-1) {ExitProcess(6);return;}
    ExitProcess(0);
}
