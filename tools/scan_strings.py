from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
roots = [root/'extracted/drv32', root/'extracted/drv64', root/'extracted/support', root/'extracted/catalog/English/PrntDriver']
pattern = re.compile(r'auto.?off|sleep|power.?save|power.?off|shutdown|eco.?smart|inactiv|\bnever\b', re.I)
report=[]
for folder in roots:
    for p in sorted(folder.rglob('*')):
        if not p.is_file(): continue
        data=p.read_bytes()
        found=[]
        for encoding, rx in [('ascii',rb'[\x20-\x7e]{4,}'),('utf-16le',rb'(?:[\x20-\x7e]\x00){4,}')]:
            for m in re.finditer(rx,data):
                s=m.group().decode(encoding)
                if pattern.search(s):
                    found.append((m.start(),encoding,s))
        if found:
            report.append('\nFILE '+str(p.relative_to(root)))
            report.extend(f'0x{o:08x} {enc}: {s[:1600]}' for o,enc,s in sorted(found))
(root/'analysis/power-strings.txt').write_text('\n'.join(report)+'\n')
print(f'{len(report)} lines written')
