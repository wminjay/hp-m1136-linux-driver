"""Make a source-only GPL bundle and reproduce all ten cross-built PE files."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import ast,hashlib,json,os,subprocess,sys,zipfile
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from tools.build_language_monitor_factory_win32 import SOURCES as FACTORY
from tools.build_status_gui_win32 import SOURCES as GUI
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    inputs=set(json.loads((HERE/'pi-model-v2/source-pins.json').read_text()))
    inputs.update('driver_reimplementation/native/'+name for name in (*FACTORY,*GUI))
    inputs.update(('tools/build_language_monitor_factory_win32.py','tools/build_status_gui_win32.py',
                   'test_language_monitor_factory_windows.c','test_status_gui_windows.c','test_status_gui_layout.c',
                   'driver_reimplementation/licenses/JBIG-GPL-2.0.txt'))
    visited=set()
    def python(name):
        if name in visited:return
        visited.add(name);inputs.add(name)
        for node in ast.walk(ast.parse((ROOT/name).read_text())):
            if isinstance(node,ast.ImportFrom) and node.module and node.module.startswith('test_'):python(node.module+'.py')
    for name in ('test_language_monitor_launch.py','test_language_monitor_factory.py'):python(name)
    files={name:(ROOT/name).read_bytes() for name in sorted(inputs)}
    files['BUILD.md']=(HERE/'BUILD.md').read_bytes()
    files['README.md']=b'Partial independent status launcher and sibling status UI source. Read BUILD.md. Windows execution and full driver acceptance remain unfinished.\n'
    files['SOURCE-PINS.json']=(json.dumps({n:pin(b) for n,b in files.items()},indent=2)+'\n').encode()
    delivery=HERE/'delivery';delivery.mkdir(mode=0o700)
    archive=delivery/'m1136-language-monitor-launch-source.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,raw in sorted(files.items()):
            item=zipfile.ZipInfo(name,(2026,11,27,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;item.external_attr=0o100644<<16;z.writestr(item,raw)
    archive.chmod(0o600);source=HERE/'source-only-rebuild';source.mkdir(mode=0o700)
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist())==set(files)
        assert not any(n.lower().endswith(('.dll','.exe','.sys','.lib','.iso')) for n in z.namelist())
        for name in z.namelist():
            data=z.read(name);assert data==files[name];path=source/name
            assert path.resolve().is_relative_to(source.resolve());path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as stream:stream.write(data)
    output=HERE/'source-rebuild-builds';output.mkdir(mode=0o700)
    def rebuild(row):
        args=list(row['argv']);args[0]=sys.executable;args[1]=str(source/'tools'/Path(args[1]).name)
        label=row['label'];work=output/label;args[args.index('--output')+1]=str(work)
        r=subprocess.run(args,capture_output=True,timeout=180)
        for stream in ('stdout','stderr'):(output/(label+'.'+stream)).write_bytes(getattr(r,stream))
        assert r.returncode==0 and not r.stderr,r.stderr.decode(errors='replace')
        built=json.loads((work/'build-result.json').read_text());original=HERE/'builds-release'/label;old=json.loads((original/'build-result.json').read_text())
        assert built['sources']==old['sources'] and built['artifacts']==old['artifacts']
        for name,expected in built['artifacts'].items():assert pin((work/name).read_bytes())==expected and (work/name).read_bytes()==(original/name).read_bytes()
        return dict(label=label,argv=args,wait=0,artifacts=built['artifacts'],source_pins_match=True,PE_byte_identical=True)
    with ThreadPoolExecutor(max_workers=2) as pool:rebuilt=list(pool.map(rebuild,json.loads((HERE/'build-release-results.json').read_text())))
    result=dict(result='PASS-source-only-ten-PE-rebuild',archive=pin(archive.read_bytes()),path=str(archive.relative_to(ROOT)),files=len(files),build_groups=rebuilt,Windows_executions=0,driver_complete=False)
    (HERE/'source-rebuild-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='build_groups'}))
if __name__=='__main__':main()
