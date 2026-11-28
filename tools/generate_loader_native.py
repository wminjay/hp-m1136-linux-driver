"""Generate native interface facts from the two fixed reviewed manifests.

No vendor machine code/function bodies, DLL load, SDK invocation or PE execution.
Use --check to detect stale generated data without modifying anything.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PINS={'loader_manifest.json':'170553dd5a57fa45b2df8f46c8d6f5cb826d9c375d6ba443fce6533fe2d55791',
      'loader_unload_manifest.json':'c7eaec113d75bc322b157552a0f8e489e6ccf364596347376fc684f7a5691c4b'}


def generate():
    manifests=[]
    for name,pin in PINS.items():
        raw=(ROOT/'driver_reimplementation/data'/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=pin:raise ValueError('Unreviewed '+name)
        manifests.append(json.loads(raw))
    load,unload=manifests;libraries=load['libraries'];releases=unload['libraries']
    if len(libraries)!=len(releases) or len(libraries)!=38:raise ValueError('38 matching libraries required')
    handles={row['handle_slot']:i for i,row in enumerate(libraries)}
    slots={b['slot']:i for i,b in enumerate(b for row in libraries for b in row['bindings'])}
    if len(handles)!=38 or len(slots)!=1603:raise ValueError('Unique native slots required')
    def quote(value):
        if type(value) is not str or not value or any(not 32<=ord(c)<=126 for c in value):raise ValueError('ASCII interface fact')
        return json.dumps(value)
    bindings=[];clears=[];specs=[];retained=[]
    for i,(row,release) in enumerate(zip(libraries,releases)):
        for key in ('handle_slot','primary_mask','secondary_mask'):
            if row[key]!=release[key]:raise ValueError('Mismatched load/unload selector')
        owned={b['slot'] for b in row['bindings']}
        if set(release['clear_slots'])&set(release['retained_slots']) or set(release['clear_slots'])|set(release['retained_slots'])!=owned:
            raise ValueError('Incomplete native clear/retain partition')
        specs.append('    {%s,%s,UINT32_C(0x%x),UINT32_C(0x%x),UINT32_C(0x%x),%d,%d,%d,%d},'%(
            quote(row['name']),quote(row['handle_slot']),row['primary_mask'],row['secondary_mask'],row['reported_mask'],
            len(bindings),len(row['bindings']),len(clears),len(release['clear_slots'])))
        for binding in row['bindings']:
            export=binding['export'];name=quote(export) if type(export) is str else 'NULL'
            ordinal=export if type(export) is int else 0
            if not 0<=ordinal<=65535:raise ValueError('Word ordinal')
            bindings.append('    {%s,%d,%d,%d},'%(name,ordinal,slots[binding['slot']],handles[binding['source_handle']]))
        clears.extend(slots[name] for name in release['clear_slots']);retained.extend(release['retained_slots'])
    if len(bindings)!=1603 or len(clears)!=1595 or len(set(clears))!=1595 or len(retained)!=8:raise ValueError('Native table counts')
    if load['report_only_handles']!={'m_hLDKrnDll':0x20000}:raise ValueError('Report-only handle')
    out=['/* SPDX-License-Identifier: GPL-2.0-or-later */','/* Generated interface data; do not edit. */']
    out.extend('/* '+name+' SHA256 '+pin+' */' for name,pin in PINS.items())
    out+=['const struct lc_library_spec lc_libraries[LC_LIBRARIES]={',*specs,'};',
          'const struct lc_binding_spec lc_bindings[LC_SYMBOLS]={',*bindings,'};',
          'const uint16_t lc_clear_order[LC_CLEARS]={']
    for i in range(0,len(clears),20):out.append('    '+','.join(map(str,clears[i:i+20]))+',')
    out+=['};','const char *const lc_symbol_names[LC_SYMBOLS]={']
    out.extend('    '+quote(name)+',' for name in slots)
    out+=['};','const uint16_t lc_vector_library=%d,lc_vector_init=%d,lc_vector_free=%d;'%(
        handles['m_hLVKrnDll'],slots['pL_VecInit'],slots['pL_VecFree'])]
    return ('\n'.join(out)+'\n').encode('ascii')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');args=parser.parse_args()
    data=generate();path=ROOT/'driver_reimplementation/native/loader_tables.inc'
    if args.check:
        if path.read_bytes()!=data:raise ValueError('Stale native loader tables')
    else:path.write_bytes(data)
    print(json.dumps(dict(path=str(path),bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),checked=args.check)))


if __name__=='__main__':main()
