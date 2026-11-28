/* SPDX-License-Identifier: GPL-2.0-or-later
 * Bounded parser memory/boundary tests only. No process, root path or USB. */
#include "print_first_page_authority.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned cases;
static void need(int value) { ++cases;if(!value) exit(1); }
static int parse(const char *p,size_t n,unsigned pid) {
    uint64_t out=UINT64_C(0x1234);int rc=pfa_parse_parent_stat(p,n,pid,&out);
    need(rc==0 || rc==-1);
    if(rc) need(out==UINT64_C(0x1234));else need(out>0);
    return rc;
}
int main(void) {
    char raw[4096],changed[4096];size_t n=fread(raw,1,sizeof(raw),stdin);
    need(!ferror(stdin) && n>0 && n<sizeof(raw) && raw[n-1]=='\n');
    char *end=NULL;for(size_t i=0;i+2<n;++i) if(raw[i]==')' && raw[i+1]==' ') end=raw+i;
    need(end && end[2]=='D');size_t state=(size_t)(end-raw)+2;
    uint64_t out=0;need(!pfa_parse_parent_stat(raw,n,3385,&out) && out==22720552);
    for(size_t i=0;i<n;++i) need(parse(raw,i,3385)!=0);
    const char good[]="RSD",bad[]="TtZXxI?";
    for(size_t i=0;i<sizeof(good)-1;++i) { memcpy(changed,raw,n);changed[state]=good[i];need(!parse(changed,n,3385)); }
    for(size_t i=0;i<sizeof(bad)-1;++i) { memcpy(changed,raw,n);changed[state]=bad[i];need(parse(changed,n,3385)!=0); }
    need(parse(raw,n,0)!=0);need(parse(raw,n,3384)!=0);need(parse(raw,n,UINT32_C(2147483648))!=0);
    need(parse(raw,0,3385)!=0);need(parse(NULL,n,3385)!=0);need(parse(raw,SIZE_MAX,3385)!=0);
    need(pfa_parse_parent_stat(raw,n,3385,NULL)!=0);
    /* Systematically exercise byte and length framing under ASan/UBSan;
     * noncritical numeric/comm changes may legitimately remain parseable. */
    for(size_t i=0;i<n;++i) for(unsigned kind=0;kind<3;++kind) {
        memcpy(changed,raw,n);changed[i]=kind==0?0:kind==1?'x':' ';
        (void)parse(changed,n,3385);
    }
    printf("%u parent-stat checks; parser only, no process or device\n",cases);
    return 0;
}
