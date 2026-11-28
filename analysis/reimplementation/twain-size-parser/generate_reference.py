"""Acquire original default-C numeric parsing, with explicit Unicode OS fixtures."""
from pathlib import Path
from fractions import Fraction
import decimal,hashlib,json,random,struct,time
from original_parser import Original
from model import parse
HERE=Path(__file__).resolve().parent
SPACES={c:8 if c in (0x1680,0x2000,0x2001,0x2002,0x2003,0x2004,0x2005,0x2006,0x2007,0x2008,0x2009,0x200a,0x2028,0x2029,0x202f,0x205f,0x3000) else 0 for c in (0x100,0x1680,*range(0x2000,0x200c),0x2028,0x2029,0x202f,0x205f,0x3000,0xfeff,0xd800,0xdc00,0xffff,0x4e2d)}
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def decimal_text(value):
    with decimal.localcontext() as ctx:
        ctx.prec=1600;return format(decimal.Decimal(value.numerator)/decimal.Decimal(value.denominator),'f')
def inputs():
    rows=[]
    def add(kind,text):rows.append((kind,text))
    for text in ('','abc','+','-','.','+.','-.','-abc','-0','+0','-0.0','000000',' \t-0junk','1d2','1D-2','1e','1e+','1d-','1.','-.5','1+2','1-2','1,5','0x10','0x1p4','nan','-nan','inf','-infinity','1#INF','1.#QNAN','  +2.5junk','2.675','8.51000000000001','1\x00200','2.5\x001e20'):
        add('grammar',text)
    for char in range(256):add('default-C-leading-table',chr(char)+'1.5')
    for char in SPACES:
        for prefix in ('',' \t'):
            add('explicit-Unicode-OS-classification',prefix+chr(char)+'1.5')
        add('Unicode-token-delimiter','1.5'+chr(char)+'e10')
    for point in ('','.'):
        for last in range(10):
            for discarded in range(10):add('24th-digit-self-rounding',point+'12345678901234567890123'+str(last)+str(discarded))
    for exponent in (-1077,-1076,-1075,-1074,-1073,-1024,-1023,-1022,-100,-53,-2,-1,0,1,2,52,53,100,512,1023):
        for k in (0,1,2,3,4,5,6,7,4503599627370495):
            value=Fraction(2)**exponent*(1+Fraction(2*k+1,2**53))
            for sign in (1,-1):add('binary-midpoint-and-subnormal',decimal_text(sign*value))
    for exponent in (-6000,-5202,-5201,-5200,-4096,-400,-399,-325,-324,-323,-308,308,309,399,400,4096,5200,5201,5202,6000):
        for mantissa in ('0','1','-1','1234567890123456789012399'):
            add('saturated-exponent-and-range',mantissa+'e'+str(exponent))
    for text in ('0'*1024+'1','1'+'0'*5000+'e-5000','0.'+'0'*5000+'1e5001','\t'*1024+'2.5','1e'+'0'*2048+'2','1e-'+'0'*2048+'2'):
        add('long-token',text)
    rng=random.Random(1136002)
    for i in range(8192):
        digits=''.join(str(rng.randrange(10)) for _ in range(rng.randrange(1,100)));at=rng.randrange(len(digits)+1)
        text=rng.choice(('','+','-',' \t-','\u00a0+'))+digits[:at]+'.'+digits[at:]+rng.choice(('e','E','d','D'))+str(rng.randrange(-380,381))+rng.choice(('','garbage',',123'))
        add('random-decimal-normal-subnormal-range',text)
    return rows
def main():
    start=time.monotonic();o=Original();rows=[];wire=bytearray();kinds={};callback_cases=0
    with (HERE/'reference-progress.jsonl').open('x') as log:
        for index,(kind,text) in enumerate(inputs()):
            raw=o.parse(text,SPACES);expected=parse(text) if not o.classifications else None
            if expected is not None:assert expected==raw,(index,kind,text,expected.hex(),raw.hex())
            callback_cases+=bool(o.classifications);kinds[kind]=kinds.get(kind,0)+1
            rows.append(dict(kind=kind,text=text,callback_calls=len(o.classifications),offset=len(wire),**pin(raw)));wire.extend(raw)
            if index%128==0:log.write(json.dumps(dict(case=index,kind=kind,elapsed=time.monotonic()-start))+'\n');log.flush()
    (HERE/'number-cases.json').write_text(json.dumps(rows,indent=2,ensure_ascii=True)+'\n');(HERE/'original-number-vectors.bin').write_bytes(wire)
    result=dict(result='ACQUIRED-original-default-C-wtof-CRT-numeric-conversion',original_sha256=o.sha,entry='0x1003aeca',cases=len(rows),categories=kinds,Unicode_OS_callback_cases=callback_cases,Unicode_OS_classification_fixture=SPACES,vectors=pin(wire),original_CRT_conversion_executed=True,original_CRT_float_initializer_executed=True,x87_control_word='0x027f',fixtures=['default-C TLS/FLS/locale, last-error and locks as in frozen dimensions oracle','caller-owned UTF16 input and fstp qword output','GetStringTypeW is an explicit classification fixture for leading code units>=256; native Windows category membership is not proven'],whole_original_Size_UI_executed=False,Windows_execution=False,USB_opened=False,driver_complete=False,seconds=time.monotonic()-start)
    (HERE/'reference.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
