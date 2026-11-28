from pathlib import Path
import re, struct
root=Path(__file__).resolve().parents[1]
p=root/'extracted/drv32/HPM1210LM.dll'
data=p.read_bytes()
lines=[]
for m in re.finditer(rb'[\x09\x0a\x0d\x1b\x20-\x7e]{4,}\x00', data[0x1d440:0x1d740]):
    offset=0x1d440+m.start()
    lines.append(f'VA 0x{0x10000000+offset:08x}: {m.group()[:-1]!r}')
lines.append('Object vtable at 0x1001d4cc: '+repr([hex(x) for x in struct.unpack_from('<10I',data,0x1d4cc)]))
(root/'analysis/lm-command-strings.txt').write_text('\n'.join(lines)+'\n')
print('\n'.join(lines))
