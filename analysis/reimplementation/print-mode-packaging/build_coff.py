"""Compile the independent SU packaging core for both Windows object architectures."""
import argparse,hashlib,json,struct,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();out.mkdir(exist_ok=False)
 names=['print_packaging.c','print_packaging.h','print_context.h','print_mode.h','print_devparams.h','print_parameters.h'];sources={n:hashlib.sha256((ROOT/'driver_reimplementation/native'/n).read_bytes()).hexdigest() for n in names};commands=[];artifacts={}
 for arch,target,machine in [('x86','i686-pc-windows-msvc',0x14c),('x64','x86_64-pc-windows-msvc',0x8664)]:
  obj=out/f'packaging-{arch}.obj';argv=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+target,'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-fno-builtin','-c',str(ROOT/'driver_reimplementation/native/print_packaging.c'),'-o',str(obj)]
  r=subprocess.run(argv,capture_output=True,timeout=60);(out/(arch+'.stdout')).write_bytes(r.stdout);(out/(arch+'.stderr')).write_bytes(r.stderr);commands.append(dict(argv=argv,exit=r.returncode));assert r.returncode==0,r.stderr
  b=obj.read_bytes();assert struct.unpack_from('<H',b)[0]==machine;artifacts[arch]=dict(machine=machine,**pin(b))
 result=dict(result='passed-COFF-compilation',sources=sources,commands=commands,artifacts=artifacts,linked=False,executed=False,Windows_native=False)
 (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
