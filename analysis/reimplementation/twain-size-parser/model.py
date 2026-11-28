"""Independent integer prototype of the legacy numeric conversion, for research."""
from fractions import Fraction
import re,struct
def rounded(n,d,even=True):
    q,r=divmod(n,d);return q+(2*r>d or (even and 2*r==d and q&1))
def normalize(q):
    e=q.numerator.bit_length()-q.denominator.bit_length()
    if q<Fraction(2)**e:e-=1
    z=q*Fraction(2)**(79-e);m=rounded(z.numerator,z.denominator)
    if m>>80:m>>=1;e+=1
    return m,e
POWERS={(sign,row,digit):normalize(Fraction(10)**(sign*digit*(8**row))) for sign in (-1,1) for row in range(3) for digit in range(1,8)}
def multiply(a,b):
    am,ae=a;bm,be=b
    # Original multiplication excludes partial products below column4.
    product=sum(((am>>(16*i))&65535)*((bm>>(16*j))&65535)<<(16*(i+j-4)) for i in range(5) for j in range(5) if i+j>=4)
    e=ae+be+1
    if product>>95==0:product<<=1;e-=1
    m=rounded(product,65536)
    if m>>80:m>>=1;e+=1
    return m,e
def bits(m,e,negative):
    if not m:return negative<<63
    original_e=e
    n=rounded(m,1<<27,False)
    if n>>53:n>>=1;e+=1
    if e>=1024:return (negative<<63)|0x7ff0000000000000
    if e>=-1022:return (negative<<63)|((e+1023)<<52)|(n&0xfffffffffffff)
    # Restore the unrounded intermediate for the subnormal conversion.
    shifted=(m<<16)>>(-1023-original_e)
    n=rounded(shifted,1<<43,False)>>1
    return (negative<<63)|n
def parse(text):
    # Prototype grammar; the production scanner will avoid regex/CRT.
    text=text.split('\0',1)[0].lstrip(' \t\r\n\v\f\u00a0')
    match=re.match(r'([+-]?)([0-9]*)(?:\.([0-9]*))?(?:[eEdD]([+-]?[0-9]+))?',text)
    if not match:return bytes(8)
    sign,integer,fraction,exponent=match.groups();fraction=fraction or '';negative=int(sign=='-')
    if not integer and not fraction:return bytes(8)
    digits=(integer+fraction).lstrip('0');exp=-len(fraction)
    if exponent:
        v=0
        for c in exponent.lstrip('+-'):v=min(5201,v*10+int(c))
        exp+=-v if exponent.startswith('-') else v
    if not digits:return struct.pack('<Q',negative<<63)
    count=len(digits);digits=[int(c) for c in digits[:24]]
    if count>24:
        exp+=count-24;digits[-1]+=digits[-1]>4 # actual legacy24th-digit self-rounding
    while digits[-1]==0:digits.pop();exp+=1
    integer=0
    for digit in digits:integer=integer*10+digit
    m,e=normalize(Fraction(integer))
    if exp>=400:return struct.pack('<Q',(negative<<63)|0x7ff0000000000000)
    if exp<=-400:return struct.pack('<Q',negative<<63)
    if exp:
        m&=~65535;signexp=-1 if exp<0 else 1;exp=abs(exp);row=0
        while exp:
            digit=exp&7
            if digit:m,e=multiply((m,e),POWERS[signexp,row,digit])
            exp>>=3;row+=1
    return struct.pack('<Q',bits(m,e,negative))
