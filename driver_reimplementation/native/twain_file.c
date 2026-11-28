/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_file.h"
_Static_assert(sizeof(struct tw_setup_file)==260 && offsetof(struct tw_setup_file,format)==256,"TW_SETUPFILEXFER ABI");
static uint16_t outcome(struct tw_source *s,uint16_t cc) {
    if(cc==TWC_FILE_UNCERTAIN) {s->uncertain=1;return TWC_CC_OPERATIONERROR;}
    return cc;
}
static unsigned path_length(const uint16_t path[260]) {
    if(!path[0])return 0;
    for(unsigned i=1;i<260;i++)if(!path[i])return i;
    return 0;
}
int tw_source_enable_file_transfer(struct tw_source *s,const struct tw_file_backend *b) {
    if(!s || !b || s->state!=3 || s->owner || !s->configurable || s->file_enabled || s->held || s->uncertain ||
       !b->prepare || !b->temporary || !b->write)return 0;
    s->file_backend=*b;s->file_enabled=1;s->file_setup_format=2;return 1;
}
uint16_t tw_file_setup(struct tw_source *s,uint16_t msg,struct tw_setup_file *setup) {
    if(msg!=TWC_GET && msg!=TWC_GETDEFAULT && msg!=TWC_SET && msg!=TWC_RESET)return TWC_CC_BADPROTOCOL;
    if((msg==TWC_RESET && s->state!=4) || s->state<4 || s->state>6)return TWC_CC_SEQERROR;
    if(!setup)return TWC_CC_BADVALUE;
    uint16_t path[260],cc;for(unsigned i=0;i<260;i++)path[i]=0;
    if(msg==TWC_SET) {
        unsigned n=0;while(n<256 && setup->name[n])n++;
        if(!n || n==256)return TWC_CC_BADVALUE;
        cc=outcome(s,s->file_backend.prepare(s->file_backend.context,setup->name,path));if(cc)return cc;
        if(!path_length(path))return TWC_CC_OPERATIONERROR;
        s->file_setup_format=setup->format;
    } else {
        if(msg==TWC_RESET) {for(unsigned i=0;i<260;i++)s->file_path[i]=0;s->file_setup_format=2;}
        cc=outcome(s,s->file_backend.temporary(s->file_backend.context,path));if(cc)return cc;
        /* Native GET calls GetTempFileName and changes its private path on
         * every call. It reports JFIF4 but does not copy the filename back. */
        unsigned length=path_length(path);if(!length || length>=256)return TWC_CC_BADVALUE;
        setup->format=s->file_setup_format=4;
    }
    for(unsigned i=0;i<260;i++)s->file_path[i]=path[i];
    return 0;
}
uint16_t tw_file_transfer(struct tw_source *s) {
    if(s->state!=6 || !s->held || s->done || s->uncertain)return TWC_CC_SEQERROR;
    if(s->xfer_mech!=1)return TWC_CC_BADPROTOCOL;
    if(!path_length(s->file_path))return TWC_CC_BADVALUE;
    s->page_exported=1;
    uint16_t cc=outcome(s,s->file_backend.write(s->file_backend.context,s->file_path,&s->page));if(cc)return cc;
    s->row=s->page.height;s->done=1;s->state=7;return 0;
}
