/* Synthetic single-message codec witness for Mac libcups. File descriptors
 * 0 and 1 only; no http*, scheduler APIs, device routines or command runners. */
#include <cups/ipp.h>
#include <stdio.h>
#include <string.h>

static int strings(ipp_attribute_t *a, const char *name, ipp_tag_t tag,
                   const char *const *expected, int count) {
    if (!a || !ippGetName(a) || strcmp(ippGetName(a), name) ||
        ippGetGroupTag(a) != IPP_TAG_OPERATION || ippGetValueTag(a) != tag ||
        ippGetCount(a) != count) return 0;
    for (int i=0; i<count; ++i) {
        const char *v=ippGetString(a,i,NULL);
        if (!v || strcmp(v,expected[i])) return 0;
    }
    return 1;
}
static int one(ipp_attribute_t *a,const char *name,ipp_tag_t tag,const char *value) {
    return strings(a,name,tag,&value,1);
}
static int dest(ipp_t *reply,const char *name,int ptype,int jobs) {
    return ippAddString(reply,IPP_TAG_PRINTER,IPP_TAG_NAME,"printer-name",NULL,name) &&
           ippAddInteger(reply,IPP_TAG_PRINTER,IPP_TAG_ENUM,"printer-type",ptype) &&
           ippAddInteger(reply,IPP_TAG_PRINTER,IPP_TAG_ENUM,"printer-state",IPP_PSTATE_IDLE) &&
           ippAddBoolean(reply,IPP_TAG_PRINTER,"printer-is-accepting-jobs",1) &&
           ippAddInteger(reply,IPP_TAG_PRINTER,IPP_TAG_INTEGER,"queued-job-count",jobs);
}
int main(void) {
    ipp_t *req=ippNew(), *reply=NULL;
    int rc=2,minor=0;
    if (!req || ippReadFile(0,req)!=IPP_STATE_DATA || ippGetVersion(req,&minor)!=2 || minor!=0) goto done;
    if (!one(ippFirstAttribute(req),"attributes-charset",IPP_TAG_CHARSET,"utf-8") ||
        !one(ippNextAttribute(req),"attributes-natural-language",IPP_TAG_LANGUAGE,"en")) goto done;
    int id=ippGetRequestId(req);
    if (ippGetOperation(req)==IPP_OP_CUPS_GET_PRINTERS && (id==1 || id==34)) {
        const char *keys[]={"printer-name","printer-type","printer-state","queued-job-count","printer-is-accepting-jobs"};
        if (!strings(ippNextAttribute(req),"requested-attributes",IPP_TAG_KEYWORD,keys,5) || ippNextAttribute(req)) goto done;
        reply=ippNewResponse(req);
        if (!reply || !dest(reply,"LocalClass",1,1) || !ippAddSeparator(reply) || !dest(reply,"HP_M1136",0,0)) goto done;
    } else if (ippGetOperation(req)==IPP_OP_GET_JOBS && (id==2 || id==3 || id==35)) {
        const char *uri=id==35?"ipp://localhost:631/":(id==2?"ipp://localhost:631/printers/HP_M1136":"ipp://localhost:631/classes/LocalClass");
        if (!one(ippNextAttribute(req),"printer-uri",IPP_TAG_URI,uri) ||
            !one(ippNextAttribute(req),"which-jobs",IPP_TAG_KEYWORD,"not-completed")) goto done;
        ipp_attribute_t *a=ippNextAttribute(req);
        if (!a || !ippGetName(a) || strcmp(ippGetName(a),"my-jobs") || ippGetValueTag(a)!=IPP_TAG_BOOLEAN ||
            ippGetGroupTag(a)!=IPP_TAG_OPERATION || ippGetCount(a)!=1 || ippGetBoolean(a,0)!=0) goto done;
        if (!one(ippNextAttribute(req),"requested-attributes",IPP_TAG_KEYWORD,"job-state") || ippNextAttribute(req)) goto done;
        reply=ippNewResponse(req);
        if (!reply || (id!=2 && !ippAddInteger(reply,IPP_TAG_JOB,IPP_TAG_ENUM,"job-state",IPP_JSTATE_HELD))) goto done;
    } else goto done;
    if (ippWriteFile(1,reply)==IPP_STATE_DATA) rc=0;
done:
    if (reply) ippDelete(reply);
    if (req) ippDelete(req);
    if (rc) fputs("unexpected synthetic codec input or output\n",stderr);
    return rc;
}
