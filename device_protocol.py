# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline parsers for independently documented M1136-family protocol formats.

No device I/O, command transmission, DLL loading or scan control. Power replies,
INFO STATUS, INFO PAGECOUNT and consumable XML have hardware-captured regression
fixtures. Scan headers remain synthetic/static-analysis fixtures.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET

MAX_INPUT = 1024 * 1024
MAX_SCAN_PAYLOAD = 16 * 1024 * 1024
UEL = b'\x1b%-12345X'
SCAN_MAGIC = 0x41535001  # On the wire: 41 53 50 01, not a little-endian integer.
SCAN_OPERATIONS = {
    0: 'lock-resource', 1: 'release-resource', 2: 'start-scan-job',
    3: 'cancel-scan-job', 4: 'abort-scan-job', 5: 'image-data',
    6: 'get-job-settings', 7: 'set-job-settings', 8: 'set-default-job-settings',
    9: 'start-job', 10: 'start-sheet', 11: 'start-page', 12: 'end-job',
    13: 'end-sheet', 14: 'end-page',
}


def _bounded(data: bytes) -> None:
    if len(data) > MAX_INPUT:
        raise ValueError('Input exceeds the 1 MiB offline diagnostic limit')


def parse_pjl_messages(data: bytes) -> list[dict]:
    """Parse complete FF-terminated replies; never treat an echoed query as data.

    Pagecount formats and status header formats are supported by the Windows
    monitor. Preserve numeric status codes rather than guessing their meanings.
    """
    _bounded(data)
    data = data.replace(UEL, b'')
    frames = data.split(b'\x0c')
    if frames[-1].strip(b'\r\n\x00 '):
        raise ValueError('Incomplete PJL response: missing form-feed delimiter')
    result = []
    for raw in frames[:-1]:
        lines = raw.strip(b'\r\n\x00 ').splitlines()
        if not lines:
            continue
        header = lines[0].decode('ascii', errors='strict').strip()
        body = []
        for line in lines[1:]:
            # The real device emits UTF-8 Chinese DISPLAY text even while
            # answering an unrelated ASCII query. Keep command/control fields
            # strict ASCII and decode only this localized display field.
            localized = (header in ('@PJL INFO STATUS', '@PJL USTATUS DEVICE', '@PJL USTATUS TIMED')
                         and re.fullmatch(rb'DISPLAY\s*=\s*.*', line.strip()) is not None)
            body.append(line.decode('utf-8' if localized else 'ascii', errors='strict'))
        if header == '@PJL INFO PAGECOUNT':
            match = re.fullmatch(r'(?:PAGECOUNT\s*=\s*)?([0-9]+)', '\n'.join(body).strip())
            if match:
                result.append({'kind': 'pagecount', 'value': int(match[1])})
        elif header in ('@PJL INFO STATUS', '@PJL USTATUS DEVICE', '@PJL USTATUS TIMED'):
            fields = {}
            for line in body:
                match = re.fullmatch(r'([A-Z_]+)\s*=\s*(.*)', line.strip())
                if match:
                    key, value = match.groups()
                    if key in fields and fields[key] != value:
                        raise ValueError(f'Conflicting PJL field {key}')
                    fields[key] = value
            code = fields.get('CODE', '')
            if re.fullmatch(r'[0-9]+', code):
                online = {'TRUE': True, 'FALSE': False}.get(fields.get('ONLINE', ''))
                result.append({'kind': 'status', 'header': header, 'code': int(code),
                               'online': online, 'display': fields.get('DISPLAY'), 'fields': fields})
        elif header.startswith('@PJL INQUIRE '):
            name = header.removeprefix('@PJL INQUIRE ')
            value = '\n'.join(body).strip()
            if name in ('POWERSAVETIME', 'INACTIVEOFFTIME') and re.fullmatch(r'[0-9]+', value):
                result.append({'kind': 'setting', 'name': name, 'value': int(value)})
            elif name in ('SERVICEID', 'LANG') and value:
                result.append({'kind': 'setting', 'name': name, 'value': value})
    return result


def _local(tag: str) -> str:
    return tag.rsplit('}', 1)[-1]


def _child(node: ET.Element, name: str) -> ET.Element | None:
    return next((e for e in node if _local(e.tag) == name), None)


def _text(node: ET.Element | None, name: str) -> str | None:
    if node is None:
        return None
    element = _child(node, name)
    if element is None or element.text is None:
        return None
    return element.text.strip()


def _parse_xml(data: bytes, description: str) -> ET.Element:
    _bounded(data)
    text = data.decode('utf-8-sig', errors='strict')
    if re.search(r'<!\s*(DOCTYPE|ENTITY)\b', text, re.I):
        raise ValueError('DTD and entity declarations are not permitted')
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f'Malformed {description} XML') from exc


def parse_consumables_xml(data: bytes) -> list[dict]:
    """Parse an offline UTF-8 ConsumableConfigDyn body, not an HTTP response.

    Missing/negative/out-of-range percentage is unknown, never zero percent.
    Namespace prefixes may differ; keep state/label strings verbatim.
    """
    root = _parse_xml(data, 'consumable')
    if _local(root.tag) != 'ConsumableConfigDyn':
        raise ValueError('Not a ConsumableConfigDyn document')
    result = []
    for node in root.iter():
        if _local(node.tag) != 'ConsumableInfo':
            continue
        life = _child(node, 'ConsumableLifeState')
        raw = _text(node, 'ConsumablePercentageLevelRemaining')
        percent = int(raw) if raw is not None and re.fullmatch(r'-?[0-9]+', raw) else None
        if percent is not None and not 0 <= percent <= 100:
            percent = None
        result.append({'label': _text(node, 'ConsumableLabelCode'),
                       'state': _text(life, 'ConsumableState'),
                       'brand': _text(life, 'Brand'),
                       'product_number': _text(node, 'ProductNumber'),
                       'serial_number': _text(node, 'SerialNumber'),
                       'percentage_remaining': percent, 'percentage_raw': raw})
    return result


def _reported_xml_values(root: ET.Element, group: str, name: str, description: str) -> list[str]:
    values = []
    for node in root:
        if _local(node.tag) != group:
            continue
        for field in node:
            if _local(field.tag) != name:
                continue
            value = (field.text or '').strip()
            if len(field) or not value or len(value) > 128 or len(values) >= 64:
                raise ValueError(f'Invalid or excessive {description}')
            values.append(value)
    return values


def parse_product_status_xml(data: bytes) -> list[str]:
    """Preserve the categories reported by ProductStatusDyn in document order."""
    root = _parse_xml(data, 'product status')
    if _local(root.tag) != 'ProductStatusDyn':
        raise ValueError('Not a ProductStatusDyn document')
    return _reported_xml_values(root, 'Status', 'StatusCategory', 'product status categories')


PRODUCT_CONFIG_NAMESPACES = tuple(
    f'http://www.hp.com/schemas/imaging/con/ledm/productconfigdyn/{version}'
    for version in ('2007/11/05', '2009/03/16')
)
HP_DATA_DICTIONARY = '{http://www.hp.com/schemas/imaging/con/dictionaries/1.0/}'
PRODUCT_CONFIG_FIELDS = (
    ('MakeAndModel', 'make_and_model'),
    ('SerialNumber', 'serial_number'),
    ('ProductNumber', 'product_number'),
    ('ServiceID', 'service_id'),
)


def parse_product_config_xml(data: bytes) -> dict:
    """Read the identifiers used by the original GetPrinterInformation path."""
    root = _parse_xml(data, 'product configuration')
    if root.tag not in {f'{{{ns}}}ProductConfigDyn' for ns in PRODUCT_CONFIG_NAMESPACES}:
        raise ValueError('Not a ProductConfigDyn document')
    groups = {f'{{{ns}}}ProductInformation' for ns in PRODUCT_CONFIG_NAMESPACES}
    information = [node for node in root if node.tag in groups]
    if len(information) > 1:
        raise ValueError('Duplicate ProductInformation group')
    result = {}
    for tag, key in PRODUCT_CONFIG_FIELDS:
        fields = information[0].findall(HP_DATA_DICTIONARY + tag) if information else []
        value = (fields[0].text or '').strip() if fields else ''
        if len(fields) > 1 or (fields and len(fields[0])) or len(value) > 128:
            raise ValueError(f'Invalid product configuration {tag} field')
        result[key] = value or None
    return result


def parse_product_usage_xml(data: bytes) -> dict:
    """Read the original PrinterSubunit counter and preserve its reported text."""
    namespace = '{http://www.hp.com/schemas/imaging/con/ledm/productusagedyn/2007/12/11}'
    root = _parse_xml(data, 'product usage')
    if root.tag != namespace + 'ProductUsageDyn':
        raise ValueError('Not a ProductUsageDyn document')
    fields = root.findall(f'.//{namespace}PrinterSubunit/{HP_DATA_DICTIONARY}TotalImpressions')
    if len(fields) > 1 or (fields and len(fields[0])):
        raise ValueError('Invalid or ambiguous printer TotalImpressions field')
    raw = (fields[0].text or '').strip() if fields else None
    if raw is not None and len(raw) > 128:
        raise ValueError('Printer TotalImpressions field exceeds the receipt budget')
    total = int(raw) if raw is not None and re.fullmatch(r'[0-9]+', raw) else None
    return dict(total_impressions=total, total_impressions_raw=raw)


def parse_media_handling_xml(data: bytes) -> dict:
    """Return the tray and accessory names reported by MediaHandlingDyn."""
    root = _parse_xml(data, 'media handling')
    if _local(root.tag) != 'MediaHandlingDyn':
        raise ValueError('Not a MediaHandlingDyn document')
    return dict(input_trays=_reported_xml_values(root, 'InputTray', 'InputBin', 'input trays'),
                accessories=_reported_xml_values(root, 'Accessories', 'MediaHandlingDeviceFunctionType', 'accessories'))


def parse_media_details_xml(data: bytes) -> dict:
    """Read the reported defaults and tray media from the observed LEDM revision."""
    namespace = '{http://www.hp.com/schemas/imaging/con/ledm/mediahandlingdyn/2007/11/21}'
    root = _parse_xml(data, 'media details')
    if root.tag != namespace + 'MediaHandlingDyn':
        raise ValueError('Not a MediaHandlingDyn 2007/11/21 document')
    groups = root.findall(namespace + 'MediaHandlingInfo')
    if len(groups) > 1:
        raise ValueError('Duplicate MediaHandlingInfo group')
    trays = root.findall(namespace + 'InputTray')
    if len(trays) > 64:
        raise ValueError('Too many InputTray groups')

    def scalar(group, tag):
        fields = group.findall(HP_DATA_DICTIONARY + tag) if group is not None else []
        value = (fields[0].text or '').strip() if fields else ''
        if len(fields) > 1 or (fields and len(fields[0])) or len(value) > 128:
            raise ValueError(f'Invalid media details {tag} field')
        return value or None

    info = groups[0] if groups else None
    result = dict(default_input_tray=scalar(info, 'DefaultInputTray'),
                  default_output_bin=scalar(info, 'DefaultOutputBin'),
                  input_tray_media=[dict(input_bin=scalar(tray, 'InputBin'),
                                         media_type=scalar(tray, 'MediaType'),
                                         media_size_name=scalar(tray, 'MediaSizeName')) for tray in trays])
    if len(json.dumps(result, ensure_ascii=True)) > 24 * 1024:
        raise ValueError('Media details summary exceeds the receipt budget')
    return result


def parse_scanner_status_xml(data: bytes) -> dict:
    """Return the state reported by the management endpoint."""
    root = _parse_xml(data, 'scanner status')
    if _local(root.tag) != 'ScannerStatus':
        raise ValueError('Not a ScannerStatus document')
    result = {}
    for tag, key in (('ScannerState', 'scanner_state'), ('ScannerStateDescription', 'scanner_state_description')):
        fields = [field for field in root if _local(field.tag) == tag]
        value = (fields[0].text or '').strip() if fields else None
        if len(fields) > 1 or (fields and (len(fields[0]) or not value or len(value) > 128)):
            raise ValueError(f'Invalid {tag} field')
        result[key] = value
    return result


def parse_discovery_tree_xml(data: bytes) -> dict:
    """Read LEDM tree and interface entries as data, in the reported order."""
    root = _parse_xml(data, 'discovery tree')
    if _local(root.tag) != 'DiscoveryTree':
        raise ValueError('Not a DiscoveryTree document')
    resources = []
    for node in root:
        group = _local(node.tag)
        if group not in ('SupportedTree', 'SupportedIfc'):
            continue
        if len(resources) >= 256:
            raise ValueError('Too many discovery resources')
        uri_name = 'ResourceURI' if group == 'SupportedTree' else 'ManifestURI'
        entry = dict(kind='tree' if group == 'SupportedTree' else 'interface')
        for tag, key in ((uri_name, 'uri'), ('ResourceType', 'type'), ('Revision', 'revision')):
            fields = [field for field in node if _local(field.tag) == tag]
            value = (fields[0].text or '').strip() if fields else None
            if len(fields) > 1 or (fields and (len(fields[0]) or not value or len(value) > 512)):
                raise ValueError(f'Invalid discovery resource {tag}')
            entry[key] = value
        if entry['uri'] is None:
            raise ValueError('Discovery resource has no URI')
        resources.append(entry)
    # The parsed values also appear in the bounded management receipt.
    if len(json.dumps(resources, ensure_ascii=True)) > 24 * 1024:
        raise ValueError('Discovery resource summary exceeds the receipt budget')
    return dict(resources=resources)


def parse_scan_header(data: bytes) -> dict:
    """Decode exactly a 32-byte header; does not start or control scanning."""
    if len(data) != 32:
        raise ValueError('Scan header must contain exactly 32 bytes')
    words = struct.unpack('>8I', data)
    if words[0] != SCAN_MAGIC:
        raise ValueError('Invalid scanner signature or wrong byte order')
    if words[5] > MAX_SCAN_PAYLOAD:
        raise ValueError('Scanner payload length exceeds the diagnostic limit')
    return {'signature': '41535001', 'operation': words[1],
            'operation_name': SCAN_OPERATIONS.get(words[1], 'unknown'),
            'status': words[4], 'payload_length': words[5],
            'unknown_words': {'offset_08': words[2], 'offset_0c': words[3],
                              'offset_18': words[6], 'offset_1c': words[7]}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('kind', choices=('pjl', 'consumables', 'scan-header'))
    ap.add_argument('file', type=Path, help='Existing local response/fixture file; no device access')
    args = ap.parse_args()
    if not args.file.is_file():
        ap.error('Input must be an existing regular response/fixture file')
    with args.file.open('rb') as stream:
        data = stream.read(MAX_INPUT + 1)
    _bounded(data)
    parsers = {'pjl': parse_pjl_messages, 'consumables': parse_consumables_xml,
               'scan-header': parse_scan_header}
    print(json.dumps({'mode': 'offline-file-parse', 'source_file': str(args.file),
                      'result': parsers[args.kind](data)}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
