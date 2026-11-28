/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_progress_win32.h"
#include "twain_progress_win32_api.h"
static struct {
    void *module,*window,*parent,*cancel_context;
    uint16_t (*cancel)(void *);
    uint32_t thread;
    unsigned alive,uncertain,cancel_requested;
} view;
static void zero(void *out,size_t n) {unsigned char *p=out;for(size_t i=0;i<n;i++)p[i]=0;}
static int gui(void) {return !view.module || GetCurrentThreadId()==view.thread;}
static void caption(uint16_t id) {
    static const uint16_t busy[]={'B','u','s','y','.','.','.',0};
    static const uint16_t processing[]={'P','r','o','c','e','s','s','i','n','g','.','.','.',0};
    static const uint16_t cancelling[]={'C','a','n','c','e','l','i','n','g','.','.','.',0};
    static const uint16_t empty[]={0};
    (void)SetDlgItemTextW(view.window,1027,id==0x6aa?busy:id==0x6ad?processing:id==0x7e6?cancelling:empty);
}
static void cancel(int close_key) {
    if(view.cancel_requested)return;
    view.cancel_requested=1;
    if(view.cancel && view.cancel(view.cancel_context))view.uncertain=1;
    if(close_key)(void)ShowWindow(view.window,0);else caption(0x7e6);
}
intptr_t SW_CALL tw_progress_win32_procedure(void *window,uint32_t msg,uintptr_t w,intptr_t l) {
    if(msg==0x110) {
        if(!view.module || view.window || (void *)l!=&view)return 0;
        view.window=window;view.alive=1;
        (void)SendDlgItemMessageW(window,1026,0x406,0,100);
        (void)SendDlgItemMessageW(window,1026,0x2001,0,0xffffff);
        (void)SendDlgItemMessageW(window,1026,0x409,0,0x3cc828);
        caption(0x6aa);return 1;
    }
    if(window!=view.window || !view.alive)return 0;
    if(msg==0x82) {view.alive=0;return 0;}
    if(msg==0x10) {cancel(1);return 1;}
    if(msg==0x111 && (uint16_t)w==2 && !(uint16_t)(w>>16)) {
        if(!l)cancel(1);else if(IsWindowVisible((void *)l))cancel(0);
        return 1;
    }
    if(msg==0x40a) {
        uint32_t packed=(uint32_t)l,current=packed&65535u,total=packed>>16;
        uint32_t position=total?current*100/total:current;
        (void)SendDlgItemMessageW(window,1026,0x402,position,0);caption((uint16_t)w);(void)SetActiveWindow(window);return 0;
    }
    return 0;
}
/* Independently constructed standard DLGTEMPLATE, with original 1019 dialog
 * and control geometry/IDs. No HP bitmaps, SDK binary, resources or MFC. */
struct template {union {uint32_t alignment;uint16_t data[512];} buffer;size_t words;};
static void word(struct template *t,uint16_t n) {t->buffer.data[t->words++]=n;}
static void dword(struct template *t,uint32_t n) {word(t,(uint16_t)n);word(t,(uint16_t)(n>>16));}
static void text(struct template *t,const char *s) {do {word(t,(unsigned char)*s);}while(*s++);}
static void align(struct template *t) {if(t->words&1)word(t,0);}
static void item(struct template *t,uint32_t style,int x,int y,int w,int h,uint16_t id,uint16_t atom,const char *cl,const char *title) {
    align(t);dword(t,style);dword(t,0);word(t,(uint16_t)x);word(t,(uint16_t)y);word(t,(uint16_t)w);word(t,(uint16_t)h);word(t,id);
    if(atom) {word(t,65535);word(t,atom);}else text(t,cl);
    text(t,title);word(t,0);
}
static void make_template(struct template *t) {
    t->words=0;dword(t,0x80c000c8);dword(t,0);word(t,3);word(t,0);word(t,0);word(t,226);word(t,67);
    word(t,0);word(t,0);text(t,"Scanning Progress");word(t,8);text(t,"MS Shell Dlg");
    item(t,0x50010000,169,46,50,14,2,128,NULL,"Cancel");
    item(t,0x50800000,7,27,212,11,1026,0,"msctls_progress32","");
    item(t,0x50020000,7,7,212,15,1027,130,NULL,"");
}
static uint16_t retire(void) {
    if(view.module && !FreeLibrary(view.module)) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    zero(&view,sizeof(view));return 0;
}
uint16_t tw_progress_win32_open(void *parent,int visible,void *context,uint16_t (*request_cancel)(void *)) {
    if(view.uncertain || !gui())return TWC_ASYNC_UNCERTAIN;
    if(view.module) {
        if(!view.alive || view.parent!=parent)return TWC_ASYNC_UNCERTAIN;
        view.cancel_requested=0;view.cancel_context=context;view.cancel=request_cancel;
        (void)SendDlgItemMessageW(view.window,1026,0x402,0,0);caption(0x6aa);(void)ShowWindow(view.window,!!visible);return 0;
    }
    if(!GetModuleHandleExW(4,(const uint16_t *)(uintptr_t)tw_progress_win32_procedure,&view.module)) {
        if(view.module) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
        return 0;
    }
    if(!view.module) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    view.thread=GetCurrentThreadId();view.parent=parent;view.cancel_context=context;view.cancel=request_cancel;
    const struct tw_common_controls controls={8,0x20};
    if(!InitCommonControlsEx(&controls))return retire();
    struct template t;make_template(&t);
    void *window=CreateDialogIndirectParamW(view.module,t.buffer.data,parent,tw_progress_win32_procedure,(intptr_t)&view);
    if(!window) {
        if(view.window) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
        return retire();
    }
    if(window!=view.window || !view.alive) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    (void)ShowWindow(window,!!visible);return 0;
}
void *tw_progress_win32_target(void) {return view.alive && !view.uncertain?view.window:NULL;}
uint16_t tw_progress_win32_close(void *context) {
    (void)context;if(view.uncertain || !gui())return TWC_ASYNC_UNCERTAIN;
    if(view.alive && (!DestroyWindow(view.window) || view.alive)) {view.uncertain=1;return TWC_ASYNC_UNCERTAIN;}
    return retire();
}
int tw_progress_win32_event(void *context,const void *event) {
    (void)context;if(!view.alive || !gui() || !event)return 0;
    struct tw_win32_message *message=(struct tw_win32_message *)event;
    if(message->window==view.parent && message->message==0x113)return 1;
    return !!IsDialogMessageW(view.window,message);
}
void tw_progress_win32_update(void *target,uint16_t id,uint32_t done,uint32_t total) {
    if(!target || (total && done>total))return;
    uint32_t packed;
    if(done<=65535 && total<=65535)packed=(total<<16)|done;
    else if(total) {
        /* Exact floor(done*100/total), with no overflowing 32-bit product
         * and no freestanding x86 64-bit division runtime dependency. */
        uint32_t remainder=0;packed=0;
        for(unsigned i=0;i<100;i++) {
            if(remainder>=total-done) {remainder-=total-done;packed++;}
            else remainder+=done;
        }
    }
    else return;
    (void)PostMessageW(target,0x40a,id,(intptr_t)packed);
}
static void pump(void) {
    if(!view.alive || !gui())return;
    struct tw_win32_message message;
    /* Dispatch this dialog's queue only. Bound the pump so a producer cannot
     * starve row transfer; leave application and thread messages to the DSM. */
    for(unsigned i=0;i<64 && view.alive && PeekMessageW(&message,view.window,0,0,1);i++) {
        if(!IsDialogMessageW(view.window,&message)) {(void)TranslateMessage(&message);(void)DispatchMessageW(&message);}
    }
}
int tw_progress_win32_cancelled(void *context) {(void)context;pump();return view.cancel_requested || view.uncertain;}
void tw_progress_win32_memory(void *context,uint32_t rows,uint32_t total) {
    (void)context;if(view.alive && gui()) {tw_progress_win32_update(view.window,0x6aa,rows,total);pump();}
}
