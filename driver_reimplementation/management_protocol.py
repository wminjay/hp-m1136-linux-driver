# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed read requests and strict bounded reply decoding; no I/O."""
import json
import re
from device_protocol import (parse_pjl_messages,parse_consumables_xml,parse_product_status_xml,
                             parse_media_handling_xml,parse_discovery_tree_xml,parse_scanner_status_xml,
                             parse_product_config_xml,parse_product_usage_xml,parse_media_details_xml,PRODUCT_CONFIG_FIELDS)

UEL=b'\x1b%-12345X'
PJL_NAMES=('POWERSAVETIME','INACTIVEOFFTIME','STATUS','PAGECOUNT')
PJL_REQUESTS={name:UEL+('@PJL '+('INQUIRE ' if name in PJL_NAMES[:2] else 'INFO ')+name+'\r\n').encode()+UEL for name in PJL_NAMES}
CONSUMABLES_REQUEST=(b'GET /DevMgmt/ConsumableConfigDyn.xml HTTP/1.1\r\nHost: localhost:3910\r\n'
    b'Content-Length: 0\r\nUser-Agent: m1136-readonly-research/1.0\r\nConnection: close\r\n\r\n')
PRODUCT_STATUS_REQUEST=CONSUMABLES_REQUEST.replace(b'ConsumableConfigDyn.xml',b'ProductStatusDyn.xml')
PRODUCT_CONFIG_REQUEST=CONSUMABLES_REQUEST.replace(b'ConsumableConfigDyn.xml',b'ProductConfigDyn.xml')
PRODUCT_USAGE_REQUEST=CONSUMABLES_REQUEST.replace(b'ConsumableConfigDyn.xml',b'ProductUsageDyn.xml')
MEDIA_HANDLING_REQUEST=CONSUMABLES_REQUEST.replace(b'ConsumableConfigDyn.xml',b'MediaHandlingDyn.xml')
DISCOVERY_TREE_REQUEST=CONSUMABLES_REQUEST.replace(b'ConsumableConfigDyn.xml',b'DiscoveryTree.xml')
SCANNER_STATUS_REQUEST=CONSUMABLES_REQUEST.replace(b'ConsumableConfigDyn.xml',b'ScannerStatusDyn.xml')
MAX_RESPONSE=65536


def _pjl_exchange(name,data):
    if name not in PJL_NAMES or type(data) is not bytes or len(data)>16384:raise ValueError('PJL query/input bound')
    end=data.rfind(b'\x0c')+1
    if not end:return None
    tail=data[end:].strip(b'\r\n\x00 ')
    if tail and tail!=UEL:
        if UEL.startswith(tail):return None
        if tail.startswith(UEL):tail=tail[len(UEL):].lstrip(b'\r\n\x00 ')
        # A complete push notification can share a USB packet with the start
        # of the requested reply. Wait for that frame's FF before decoding.
        if b'@PJL '.startswith(tail) or tail.startswith(b'@PJL '):return None
        raise ValueError('Unexpected PJL trailing bytes')
    found=[]
    messages = parse_pjl_messages(data[:end])
    for item in messages:
        if name in PJL_NAMES[:2] and item['kind']=='setting' and item['name']==name:
            found.append(dict(value=item['value']))
        elif name=='PAGECOUNT' and item['kind']=='pagecount':found.append(dict(value=item['value']))
        elif name=='STATUS' and item['kind']=='status' and item['header']=='@PJL INFO STATUS':
            found.append(dict(status_code=item['code'],online=item['online'],display=item['display']))
    if not found:return None
    if len({json.dumps(v,sort_keys=True) for v in found})!=1:raise ValueError('Conflicting matching PJL replies')
    return found[0], len(found), messages


def pjl_reply(name,data):
    exchange = _pjl_exchange(name, data)
    return exchange[0] if exchange is not None else None


# HPM1210LM's default and common status tables. These are original monitor
# values for diagnostics, separate from Linux queue or device readiness.
_MONITOR_STATUS_MASKS = {
    10007: 1024, 10023: 1024, 10031: 512, 42000: 8, 42001: 8,
    10001: 0, 10002: 128, 10003: 32768, 10004: 512,
    30016: 2097152, 40010: 262144, 40021: 4194304,
}
_MONITOR_STATUS_RANGES = (
    (11000, 12000, 16), (41000, 42000, 16), (30000, 31000, 64),
    (42000, 43000, 8), (50000, 51000, 2),
)


def _monitor_status(code):
    mask = _MONITOR_STATUS_MASKS.get(code)
    if mask is None:
        mask = next((mask for lo, hi, mask in _MONITOR_STATUS_RANGES if lo <= code < hi), None)
    if mask is None:
        return dict(mapped=False, severity=0, mask=0)
    return dict(mapped=True, severity=3 if code < 20000 else 2, mask=mask)


def printer_status_reply(data):
    """Project a matching INFO STATUS and identify push notices separately."""
    exchange = _pjl_exchange('STATUS', data)
    if exchange is None:
        return None
    result, matching_replies, messages = exchange
    notification_sources = {'@PJL USTATUS DEVICE': 'device', '@PJL USTATUS TIMED': 'timed'}
    notifications = [
        dict(source=notification_sources[item['header']], status_code=item['code'], online=item['online'])
        for item in messages if item['kind'] == 'status' and item['header'] in notification_sources
    ]
    summary = dict(result, original_monitor_status=_monitor_status(result['status_code']),
                   reply_match='header-only', matching_replies=matching_replies, notifications=notifications)
    if len(json.dumps(summary, separators=(',', ':'), ensure_ascii=True)) > 24 * 1024:
        raise ValueError('Printer status summary exceeds the receipt budget')
    return summary


def http_reply(data):
    """None is incomplete. No EOF/USB timeout inference, redirects or decoding."""
    if type(data) is not bytes or len(data)>MAX_RESPONSE:raise ValueError('HTTP response bound')
    end=data.find(b'\r\n\r\n')
    if end<0:
        if len(data)>8192:raise ValueError('HTTP header bound')
        return None
    if end>8192:raise ValueError('HTTP header bound')
    lines=data[:end].split(b'\r\n');match=re.fullmatch(rb'HTTP/1\.[01] ([1-5][0-9]{2}) [\x20-\x7e]{0,128}',lines[0])
    if not match or len(lines)>65:raise ValueError('HTTP status/header profile')
    headers={}
    for line in lines[1:]:
        key,sep,value=line.partition(b':');key=key.lower()
        if (not sep or len(line)>2048 or not re.fullmatch(rb"[!#$%&'*+.^_`|~0-9a-z-]+",key) or
            not re.fullmatch(rb'[\x09\x20-\x7e]*',value)):raise ValueError('HTTP header syntax')
        if key in headers and key in (b'content-length',b'transfer-encoding',b'content-encoding'):
            raise ValueError('Duplicate HTTP framing header')
        headers[key]=value.strip(b' \t')
    if headers.get(b'content-encoding',b'identity').lower()!=b'identity':raise ValueError('Encoded HTTP body unsupported')
    offset=end+4;body=data[offset:];length=headers.get(b'content-length');transfer=headers.get(b'transfer-encoding')
    if transfer is not None:
        if transfer.lower()!=b'chunked' or length is not None:raise ValueError('Ambiguous/unsupported HTTP framing')
        position=0;pieces=[]
        while True:
            e=body.find(b'\r\n',position)
            if e<0:return None
            line=body[position:e];token=line.split(b';',1)[0]
            if not re.fullmatch(rb'[0-9a-fA-F]{1,8}',token) or len(line)>2048:raise ValueError('HTTP chunk size')
            size=int(token,16);position=e+2
            if size>MAX_RESPONSE:raise ValueError('HTTP chunk bound')
            if size==0:
                trailers=0
                while True:
                    e=body.find(b'\r\n',position)
                    if e<0:return None
                    line=body[position:e];position=e+2
                    if not line:break
                    trailers+=1;key,sep,value=line.partition(b':')
                    if not sep or trailers>32 or len(line)>2048 or key.lower() in (b'content-length',b'transfer-encoding'):
                        raise ValueError('HTTP trailer')
                if position!=len(body):raise ValueError('Bytes after complete HTTP response')
                decoded=b''.join(pieces);break
            if len(body)<position+size+2:return None
            if body[position+size:position+size+2]!=b'\r\n':raise ValueError('HTTP chunk terminator')
            pieces.append(body[position:position+size]);position+=size+2
    else:
        if length is None or not re.fullmatch(rb'0|[1-9][0-9]{0,4}',length):raise ValueError('Explicit HTTP length required')
        size=int(length)
        if size>MAX_RESPONSE:raise ValueError('HTTP body bound')
        if len(body)<size:return None
        if len(body)!=size:raise ValueError('Bytes after complete HTTP response')
        decoded=body
    return dict(status=int(match[1]),content_type=headers.get(b'content-type',b'').decode('ascii'),body=decoded)


def consumables_reply(data):
    response=http_reply(data)
    if response is None:return None
    if response['status']!=200:raise ValueError('Consumable HTTP status is not 200; no follow-up request')
    if response['content_type'].split(';',1)[0].strip().lower() not in ('text/xml','application/xml'):
        raise ValueError('Consumable XML media type')
    items=parse_consumables_xml(response['body'])
    if not items:raise ValueError('No consumable entries')
    return dict(http_status=200,consumables=[{key:item[key] for key in ('label','state','brand','product_number','percentage_remaining')} for item in items])


def _optional_xml_reply(data, description, parser, *fields):
    response = http_reply(data)
    if response is None:
        return None
    status = response['status']
    if 100 <= status < 200:
        raise ValueError(f'An interim HTTP reply is not a final {description.lower()} response')
    result = dict.fromkeys(fields)
    result['http_status'] = status
    if status != 200:
        return result
    if response['content_type'].split(';', 1)[0].strip().lower() not in ('text/xml', 'application/xml'):
        result['response_error'] = f'{description} XML media type'
        return result
    try:
        result.update(parser(response['body']))
    except ValueError as exc:
        result['response_error'] = str(exc)
    return result


def product_status_reply(data):
    return _optional_xml_reply(data, 'Product status',
        lambda body: dict(status_categories=parse_product_status_xml(body)), 'status_categories')


def product_config_reply(data):
    return _optional_xml_reply(data, 'Product configuration', parse_product_config_xml,
                               *(key for _, key in PRODUCT_CONFIG_FIELDS))


def product_usage_reply(data):
    return _optional_xml_reply(data, 'Product usage', parse_product_usage_xml, 'total_impressions',
                               'total_impressions_raw')


def media_handling_reply(data):
    return _optional_xml_reply(data, 'Media handling', parse_media_handling_xml, 'input_trays', 'accessories')


def media_details_reply(data):
    return _optional_xml_reply(data, 'Media details', parse_media_details_xml, 'default_input_tray',
                               'default_output_bin', 'input_tray_media')


def discovery_tree_reply(data):
    return _optional_xml_reply(data, 'Discovery tree', parse_discovery_tree_xml, 'resources')


def scanner_status_reply(data):
    return _optional_xml_reply(data, 'Scanner status', parse_scanner_status_xml, 'scanner_state',
                               'scanner_state_description')
