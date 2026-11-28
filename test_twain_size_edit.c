/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "twain_size_edit.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void vectors(void) {
    uint32_t count;assert(fread(&count,4,1,stdin)==1 && count<1000000);
    for(uint32_t i=0;i<count;i++) {
        struct tz_input in;struct tz_result out;assert(fread(&in,64,1,stdin)==1);memset(&out,0xa5,sizeof(out));
        assert(!tz_edit(&in,&out));assert(fwrite(&out,64,1,stdout)==1);
    }
    assert(getchar()==EOF);
}
static void invalid(struct tz_input in) {
    struct tz_result out,prior;memset(&out,0xa5,sizeof(out));prior=out;
    assert(tz_edit(&in,&out)==10 && !memcmp(&out,&prior,sizeof(out)));
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--vectors")) {vectors();return 0;}
    assert(argc==1);struct tz_input in={1275,1754,150,150,{1000,2000,5000,8000},0,0,0,0,2.0/3.0,2.0,3.0};
    struct tz_result out;assert(!tz_edit(&in,&out) && out.accepted && !out.decision && out.region.right==3000 && out.region.bottom==5000);
    in.orientation=5;assert(!tz_edit(&in,&out) && out.accepted && out.region.left==2000 && out.region.top==6000 && out.region.right==5000 && out.region.bottom==8000);
    in.orientation=0;in.width=0.5;assert(!tz_edit(&in,&out) && !out.accepted && out.decision==1 && !memcmp(&out.region,&in.region,16));
    in.width=2;in.height=0.5;assert(!tz_edit(&in,&out) && !out.accepted && out.decision==2);
    in.constrain=1;in.ratio=100;assert(!tz_edit(&in,&out) && !out.accepted && out.decision==3);
    in.constrain=0;in.region=(struct ts_rect){0,0,8500,11690};in.width=8.51;in.height=11.69;
    assert(!tz_edit(&in,&out) && out.accepted && out.region.right==8510); /* preserve original slack */
    in.orientation=2;in.width=2;in.height=11.70;
    assert(!tz_edit(&in,&out) && out.accepted && out.region.top==-10); /* signed height tolerance */
    struct tz_input bad=in;bad.source_width=0;invalid(bad);bad=in;bad.source_height=65536;invalid(bad);
    bad=in;bad.source_dpi=0;invalid(bad);bad=in;bad.selected_dpi=32768;invalid(bad);
    bad=in;bad.unit=4;invalid(bad);bad=in;bad.orientation=8;invalid(bad);bad=in;bad.axis=2;invalid(bad);bad=in;bad.constrain=2;invalid(bad);
    bad=in;bad.ratio=0;invalid(bad);bad=in;bad.region.left=-1000001;invalid(bad);bad=in;bad.region.right=bad.region.left;invalid(bad);
    assert(tz_edit(NULL,&out)==10 && tz_edit(&in,NULL)==10);
    puts("original Size focus commit, ratio, oriented anchors, tolerances and rejection atomicity passed; synthetic only");return 0;
}
