"""Download only official WDK headers/libraries; never execute an installer."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT/'toolchain/windows-driver-lab/wdk-19041.5738'
BASE = 'https://download.microsoft.com/download/1b122713-4a55-4a95-8848-279de832a4c9/wdk/'
NS = {'b': 'http://schemas.microsoft.com/wix/2008/Burn'}
PACKAGES = {
    'package_WindowsDriverKitHeadersandLibs_x86_en_us',
    'package_WindowsDriverFrameworkHeadersandLibs_x86_en_us',
    'package_Windows7WDKHeadersandLibs_x86_en_us',
}


def main():
    manifest = (KIT/'bootstrap/0').read_bytes()
    root = ET.fromstring(manifest)
    payloads = {e.attrib['Id']: e.attrib for e in root.findall('b:Payload', NS)}
    selected = set()
    for package in root.findall('.//b:MsiPackage', NS):
        if package.attrib['Id'] in PACKAGES:
            selected.update(e.attrib['Id'] for e in package.findall('b:PayloadRef', NS))
    assert PACKAGES <= selected
    destination = KIT/'payloads'
    destination.mkdir(mode=0o700)

    def download(key):
        item = payloads[key]
        name = item['FilePath'].replace('\\', '/').split('/')[-1]
        assert name and name not in ('.', '..')
        relative = item['SourcePath'].replace('\\', '/')
        url = BASE + urllib.parse.quote(relative)
        start = time.monotonic()
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read(int(item['FileSize']) + 1)
            final = response.geturl()
        assert len(data) == int(item['FileSize']), name
        assert hashlib.sha1(data).hexdigest().upper() == item['Hash'], name
        with (destination/name).open('xb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        return dict(id=key, name=name, url=url, final_url=final, bytes=len(data),
                    manifest_sha1=item['Hash'].lower(), sha256=hashlib.sha256(data).hexdigest(),
                    seconds=time.monotonic()-start, executed=False)

    with ThreadPoolExecutor(max_workers=4) as pool:
        records = list(pool.map(download, sorted(selected)))
    result = dict(source='Microsoft Learn supported WDK versions, 19041.5738',
                  manifest_sha256=hashlib.sha256(manifest).hexdigest(),
                  selected_packages=sorted(PACKAGES), files=records,
                  executed_installers=0, total_bytes=sum(r['bytes'] for r in records))
    (KIT/'payload-receipts.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(files=len(records), total_bytes=result['total_bytes'], executed_installers=0)))


if __name__ == '__main__':
    main()
