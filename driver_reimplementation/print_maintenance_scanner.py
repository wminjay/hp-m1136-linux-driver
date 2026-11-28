# SPDX-License-Identifier: GPL-2.0-or-later
"""DATA-only reduction of AirSane's narrow ScannerStatus representation.

This is not an eSCL client. No URI/UUID/title/reason or original XML leaves
this parser. Even the idle classification is a report about one response, not
proof of a quiescent device/queue, ownership, maintenance or authorization.
"""
from xml.etree import ElementTree as ET

S='{http://schemas.hp.com/imaging/escl/2011/05/03}'
P='{http://www.pwg.org/schemas/2010/12/sm}'
TERMINAL=frozenset(('Completed','Canceled','Aborted'))
PENDING=frozenset(('Pending','Processing'))

def _need(ok):
    if not ok:raise ValueError('status outside reviewed AirSane profile')

def _fields(el,names):
    _need(not el.attrib and not (el.text or '').strip())
    fields={c.tag:c for c in el}
    _need(len(el)==len(fields)==len(names) and fields.keys()==set(names))
    return fields

def _leaf(el):
    _need(len(el)==0 and not el.attrib)
    return el.text or ''

def reduce_scanner_status(data):
    result=dict(classification='unknown',terminal_jobs=None,nonterminal_jobs=None,submit_permitted=False)
    try:
        _need(type(data) is bytes and 0<len(data)<=65536)
        text=data.decode('utf-8');_need('\x00' not in text and '<!' not in text)
        # Only the optional UTF-8 declaration emitted by the reviewed writer;
        # no DTD, external entities, comments, processing instructions or XInclude.
        declaration="<?xml version='1.0' encoding='UTF-8'?>"
        text=text.removeprefix(declaration);_need('<?' not in text)
        root=ET.fromstring(text);_need(root.tag==S+'ScannerStatus' and all(not (el.tail or '').strip() for el in root.iter()))
        fields=_fields(root,(P+'Version',P+'State',S+'Jobs'));state=_leaf(fields[P+'State'])
        _need(_leaf(fields[P+'Version'])=='2.0' and state in ('Idle','Processing'))
        jobs=fields[S+'Jobs'];_need(not jobs.attrib and not (jobs.text or '').strip() and len(jobs)<=256)
        terminal=pending=0
        for job in jobs:
            _need(job.tag==S+'JobInfo');f=_fields(job,(P+'JobUri',P+'JobUuid',S+'Age',P+'JobState',P+'ImagesCompleted',P+'JobStateReasons'))
            for tag in (P+'JobUri',P+'JobUuid',S+'Age',P+'ImagesCompleted'):_leaf(f[tag])  # Presence/shape only; not returned or dereferenced.
            reason=_fields(f[P+'JobStateReasons'],(P+'JobStateReason',));_leaf(reason[P+'JobStateReason'])
            value=_leaf(f[P+'JobState']);_need(value in TERMINAL|PENDING)
            terminal+=value in TERMINAL;pending+=value in PENDING
        return dict(result,classification='reported-busy' if state=='Processing' or pending else 'reported-idle-no-nonterminal-jobs',terminal_jobs=terminal,nonterminal_jobs=pending)
    except (ValueError,ET.ParseError):return result
