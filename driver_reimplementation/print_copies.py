# SPDX-License-Identifier: GPL-2.0-or-later
"""Device copies and host-collated sets for the mono/simplex job builder.

ZJI_DMCOPIES is the uint32 item used by HPLIP hpijs LJZjs::StartPage with
PrintContext::GetCopyCount (int). The positive int32 input domain is a software
profile, not a claim about firmware limits.
Every page is encoded from supplied pixels. No opaque job input or I/O.
"""
from .print_job import build_job,MAX_COPIES,PROLOGUE
from .print_zjs import Chunk,UIntItem,START_PAGE,WireFault,decode_stream,encode_stream,integer

def build_copies_job(pages,*,copies,max_job_bytes,collate=False):
    integer(copies,1,MAX_COPIES)
    if type(collate) is not bool: raise WireFault('Boolean collate setting required')
    if collate: return build_job(pages,max_job_bytes=max_job_bytes,collated_sets=copies)
    job=build_job(pages,max_job_bytes=max_job_bytes)
    if copies==1:return job
    chunks=[];page_count=0
    for chunk in decode_stream(job[len(PROLOGUE):]):
        if chunk.kind==START_PAGE:
            found=[item for item in chunk.items if item.identifier==4]
            if len(found)!=1 or found[0].value!=1:raise ValueError('Unexpected base per-page copy item')
            chunk=Chunk(chunk.kind,tuple(UIntItem(4,copies) if item.identifier==4 else item for item in chunk.items),chunk.data)
            page_count+=1
        chunks.append(chunk)
    if page_count!=len(pages):raise ValueError('Base job page accounting differs')
    result=PROLOGUE+encode_stream(tuple(chunks))
    if len(result)!=len(job) or len(result)>max_job_bytes:raise ValueError('Copy field changed the job extent')
    return result
