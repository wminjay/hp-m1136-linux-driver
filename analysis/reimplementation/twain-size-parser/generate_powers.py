"""Derive80-bit normalized powers from exact rationals; no vendor table copy."""
from pathlib import Path
import hashlib,json
from fractions import Fraction
from model import normalize
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
    lines=['/* SPDX-License-Identifier: GPL-2.0-or-later */','/* Generated from exact10**exponent rationals, nearest-even80-bit. */','static const struct wide powers[2][3][7]={'];rows=[]
    for sign in (-1,1):
        lines.append('    {')
        for row in range(3):
            lines.append('        {')
            for digit in range(1,8):
                exponent=sign*digit*(8**row);m,e=normalize(Fraction(10)**exponent);words=[(m>>(16*i))&65535 for i in range(5)]
                lines.append('            {{'+','.join('0x%04x'%w for w in words)+'},'+str(e)+'},');rows.append(dict(decimal_exponent=exponent,mantissa=hex(m),binary_exponent=e))
            lines.append('        },')
        lines.append('    },')
    lines.append('};');raw=('\n'.join(lines)+'\n').encode();target=ROOT/'driver_reimplementation/native/twain_number_powers.h';target.write_bytes(raw)
    (HERE/'derived-powers.json').write_text(json.dumps(dict(method='exact-rational-normalization-and-nearest-even80-bit',entries=rows,target=str(target.relative_to(ROOT)),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),vendor_table_bytes_copied=False),indent=2)+'\n')
    print('Derived42 normalized80-bit power constants from exact rationals')
if __name__=='__main__':main()
