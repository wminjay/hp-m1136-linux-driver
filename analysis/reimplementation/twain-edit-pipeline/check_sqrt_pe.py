"""Unwired compensation candidate on freestanding x86/x64 machine code."""
from pathlib import Path
import datetime,importlib.util,json,secrets,struct,subprocess
import pefile
from generate_original import HERE,pin
from check_host import LIBS
from unicorn import x86_const as X
def main():
    work=HERE/('sqrt-PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700);source=HERE/'preview_sqrt_candidate.c';helper=HERE.parent/'palette-quantize/cpu_indexed.py';spec=importlib.util.spec_from_file_location('sqrt_candidate_CPU',helper);engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine);commands=[];rows=[]
    def run(label,argv,cwd,env=None):
        r=subprocess.run(argv,cwd=cwd,env=env,capture_output=True,timeout=45)
        for n in ('stdout','stderr'):(work/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=argv,wait=r.returncode,stderr=pin(r.stderr)));assert not r.returncode and not r.stderr,r.stderr
    witnesses=[]
    for name in ('preview-sharp-compensation.json','preview-sharp-rounding.json'):
        for r in json.loads((HERE/name).read_bytes())['rows']:
            if r['preview'] and r['has_master']:witnesses.append(r)
    for arch in ('x86','x64'):
        output=work/arch;output.mkdir(mode=0o700);(output/'candidate.c').write_bytes(source.read_bytes());x86=arch=='x86'
        run(arch+'-compile',['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c','candidate.c','-o','candidate.obj'],output)
        (output/'marker.c').write_text('int _fltused=0;\n');run(arch+'-compile-marker',['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-ffreestanding','-c','marker.c','-o','marker.obj'],output)
        (output/'candidate.def').write_text('LIBRARY m1136_preview_compensation_candidate\nEXPORTS\n    pc_level\n    pc_ratio_bits\n');run(arch+'-link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:candidate.def','/out:candidate.dll','candidate.obj','marker.obj'],output,{'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':LIBS})
        path=output/'candidate.dll';p=pefile.PE(data=path.read_bytes());assert not getattr(p,'DIRECTORY_ENTRY_IMPORT',[]);cpu=engine.CPU(path,arch);mask=(1<<(32 if x86 else 64))-1;calls=0
        for r in witnesses:
            cpu.mu.reg_write(X.UC_X86_REG_FPCW,0x27f);code=cpu.call('pc_level',[v&mask for v in (r['level'],r['target_height'],r['master_height'],r['pixel'])]);actual=code-65536 if code>=32768 else code;assert actual==r['effective'],(arch,r,actual);calls+=1
        rows.append(dict(arch=arch,calls=calls,PE=pin(path.read_bytes()),imports=[],FPU_control_word='0x027f',stack_nonvolatile_integer_XMM_checked=True));print(json.dumps(rows[-1]),flush=True)
    result=dict(result='PASS-unwired-compensation-candidate-private-PE-ABI',source=pin(source.read_bytes()),rows=rows,commands=commands,calls=sum(r['calls'] for r in rows),driver_wired=False,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(str(work))
if __name__=='__main__':main()
