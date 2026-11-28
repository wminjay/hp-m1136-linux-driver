"""Witness why exact integer square-root rounding cannot replace original FP."""
import json,math
from probe_preview_sharp import main,HERE
def run():
    levels=[n for n in range(1,256) if int(n*math.sqrt(1/(n*n)))!=1]
    main(levels=tuple(v for n in levels for v in (-n,n)),profiles=tuple((1,n*n) for n in levels),output='preview-sharp-rounding.json')
    path=HERE/'preview-sharp-rounding.json';result=json.loads(path.read_bytes());counterexamples=[]
    for row in result['rows']:
        exact=math.isqrt(row['level']**2*row['target_height']//row['master_height']);exact=-exact if row['level']<0 else exact
        if row['scaled'] and exact!=row['effective']:counterexamples.append(dict(**row,exact_integer_shortcut=exact))
    result['integer_shortcut_counterexamples']=len(counterexamples);result['counterexamples']=counterexamples
    path.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(dict(cases=result['cases'],counterexamples=len(counterexamples),examples=counterexamples[:4]),indent=2))
if __name__=='__main__':run()
