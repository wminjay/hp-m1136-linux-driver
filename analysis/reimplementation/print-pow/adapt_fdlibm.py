"""Reproducible, notice-preserving adaptation of the pinned Netlib kernel."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
def main():
    s=(HERE/'upstream-e_pow.c').read_text();s=s[s.index('/*\n * ===='):]
    prefix='''#include "print_math.h"
#include <float.h>
/* Netlib fdlibm adaptation: alias-safe words, no host libm call, sqrt
 * shortcut removed, defined unsigned exponent shifts. Private kernel accepts
 * finite positive x and finite y under binary64 round-to-nearest. */
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
union npm_bits {double d; uint64_t u;};
static uint32_t low(double x) {return (uint32_t)((union npm_bits){.d=x}).u;}
static int32_t high(double x) {return (int32_t)(((union npm_bits){.d=x}).u>>32);}
static void set_low(double *x,uint32_t w) {union npm_bits u={.d=*x};u.u=(u.u&UINT64_C(0xffffffff00000000))|w;*x=u.d;}
static void set_high(double *x,uint32_t w) {union npm_bits u={.d=*x};u.u=(u.u&UINT64_C(0xffffffff))|((uint64_t)w<<32);*x=u.d;}
static double absolute(double x) {return ((union npm_bits){.u=((union npm_bits){.d=x}).u&UINT64_C(0x7fffffffffffffff)}).d;}
static double scale(double x,int n) {
  int k=(high(x)>>20)&0x7ff;
  if(!k) {x*=0x1p54;k=((high(x)>>20)&0x7ff)-54;}
  k+=n;
  if(k>0x7fe)return ((union npm_bits){.u=UINT64_C(0x7ff0000000000000)}).d;
  if(k>0) {set_high(&x,((uint32_t)high(x)&0x800fffffu)|((uint32_t)k<<20));return x;}
  if(k<=-54)return 0.0;
  set_high(&x,((uint32_t)high(x)&0x800fffffu)|((uint32_t)(k+54)<<20));return x*0x1p-54;
}
'''
    s=s.replace('#include "fdlibm.h"',prefix)
    s=s.replace('#ifdef __STDC__\nstatic const double\n#else\nstatic double\n#endif','static const double')
    s=re.sub(r'#ifdef __STDC__\s+double __ieee754_pow\(double x, double y\).*?#endif','double npm_finite_power(double x,double y)',s,flags=re.S)
    s=s.replace('int i0,i1,i,j,k,yisint,n;','int i,j,k,yisint,n;')
    s=s.replace('i0 = ((*(int*)&one)>>29)^1; i1=1-i0;','')
    s=re.sub(r'\s*if\(hy==0x3fe00000\) \{\s*/\* y is  0.5 \*/\s*if\(hx>=0\)\s*/\* x >= \+0 \*/\s*return sqrt\(x\);\s*\}','',s)
    s=s.replace('fabs(x)','absolute(x)').replace('scalbn(z,n)','scale(z,n)')
    s=s.replace('(j<<(52-k))==ly','((uint32_t)j<<(52-k))==ly')
    s=s.replace('else __HI(z) += (n<<20);','else set_high(&z,(uint32_t)high(z)+((uint32_t)n<<20));')
    s=s.replace('j += (n<<20);','j = (int32_t)((uint32_t)j+((uint32_t)n<<20));')
    s=re.sub(r'__LO\((\w+)\)\s*=\s*([^;]+);',r'set_low(&\1,\2);',s)
    s=re.sub(r'__HI\((\w+)\)\s*=\s*([^;]+);',r'set_high(&\1,\2);',s)
    s=s.replace('__HI(','high(').replace('__LO(','low(')
    assert 'return sqrt(' not in s and '__HI' not in s and 'fdlibm.h' not in s and '(n<<20)' not in s
    (ROOT/'driver_reimplementation/native/print_math_power.c').write_text(s)
if __name__=='__main__':main()
