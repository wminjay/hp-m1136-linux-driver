/* SPDX-License-Identifier: GPL-2.0-or-later. COM -> actual processor -> fake GDI. */
#include "driver_reimplementation/native/image_filter_api.h"
#define main image_filter_fixture_unused_main
#define f gdi_fixture
#define input fixture_input
#define output fixture_output
#include "test_image_filter.c"
#undef main
#undef f
#undef input
#undef output
#include "driver_reimplementation/native/image_filter_com.h"
static int32_t integration_process(struct ifc_job *job,const struct imf_request *request,struct imf_stream *in,struct imf_stream *out) {
    gdi_fixture.accepted_input=in;gdi_fixture.source_width=3;gdi_fixture.source_height=2;gdi_fixture.request=*request;
    assert(imf_tone(sizeof(void *)==4?IMF_X86:IMF_X64,request->brightness,request->contrast,&gdi_fixture.expected)==0);
    int32_t hr=imf_process(&job->engine,request,in,out,&job->written);
    assert(hr==0 && !job->engine.blocked && !gdi_fixture.allocation && gdi_fixture.starts==1 && gdi_fixture.shutdowns==1);
    return hr;
}
#define IMF_COM_REAL_ENGINE
#include "test_image_filter_com.c"
