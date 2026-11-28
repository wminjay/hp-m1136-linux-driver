"""Report only final matching source revisions; preserve earlier attempts."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def matches(v):return all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==sha for n,sha in v['source_pins'].items())
def main():
    pi=[(p,read(p)) for p in HERE.glob('pi-*/result.json') if matches(read(p))];pe=[(p,read(p)) for p in HERE.glob('PE-*/result.json') if matches(read(p))]
    assert len(pi)==len(pe)==1;pi_path,pi=pi[0];pe_path,pe=pe[0]
    packages=[(p,read(p)) for p in HERE.glob('source-*/source-rebuild-result.json')];assert len(packages)==1;package_path,package=packages[0]
    archive=package['archive'];windows=read(HERE/'windows-results.json')
    report=f'''# 保留预览列表与逐页传输：已接通有界路径

整个驱动仍未完成。本轮把实际 Win32 窗口保存的预览原图接到 pending 和公共图像传输，使用每页自己的编辑记录及物理 ROI。支持内存、native DIB 和 BMP 文件输出；正常 M1136 平板 Accept 仍重新扫描。没有给 M1136 增加 ADF 硬件能力，也没有关闭完整共享 ADF、原 SDK/UI、Windows 原生或非敏感实扫门槛。

## 页面交接和释放

Source 注册一个独立预览桥接接口，GET 查询实际保留列表，不再仅依靠选中标记。窗口原图与已取出的输出 lease 分开计数。第一次 image GET 从列表头取页，先用已有最终采集转换、缩放和有序编辑代码生成输出，成功后再移除原图；后续 INFO/传输复用同一个输出。可重试的分配/渲染失败保留该原图；未知释放同时保留未结算原图/输出及模块引用，禁止重试。

ENDXFER 退休已传输出，返回实际剩余幅数；GET 按已观察到的未知页数标志返回0/65535，EOJ保持调用者字节。RESET、取消及结束批次清空剩余原图；RESET也使已排队切页失效。关闭窗口在输出与工作线程已知结算后才归还模块引用。

实际执行原 DS_Entry/GET/END/RESET 的13个选定状态，核对 state5 下调用者 Count0失败、Count1且有图像列表时进入6，以及普通6/7的计数、清空和EOJ。该非零 Count/有列表路径现在连接到实际保留页传输。另有私有 `tw_source_accept_preview` 接受保留页面的软件适配入口；当前物理平板按钮没有改为它。原 MFC/SDK/OS/worker 边界为明确替身，原图像渲染没有在这些 pending 参考中执行。

保留图最终转换只接受 Gray 原图到 BW/Gray，或 RGB 原图到 RGB/index；跨族格式改变需重扫，当前返回 BADVALUE 并保留原图。沿用64MiB页面、16KiB行和16MiB工作区的独立预算。转换前的色表缓存与最终实际页色表分别发布，没有用全局默认编辑替代逐页记录。原完整格式/DPI提示与动态预算仍开放。

## 验证结果及限制

- 当前新增62个实际绑定入口分别运行优化和 ASan/UBSan；正常/逐页不同编辑的四格式×三传输方式、裁剪、GET/END/RESET/取消、分配重试、排队选择失效、原图/输出释放未知隔离通过。像素与此前封存的采集结果比对；每个流程只出现一次合成 Preview START，没有额外最终采集。
- 私有保留模式另有9个入口，覆盖接受/空列表、通知重入、回调禁止公开重入、失败重试及不确定所有权。源码隔离的149个方法通过，其中包括既有完整绑定与其余核心回归。测试中的 Win32/USB/GDI/文件 API 使用内存替身。
- 16个交叉构建产生18个PE；源码包重建逐字节一致。交叉链接首次发现局部大 Source 引入栈探测、结构复制引入 memcpy；隔离副本修正为模块所有的借用元数据和显式复制，x86/x64链接通过后才应用主源码。之前完成的 ARM 版本保留为历史，不能代替最终修订。
- 既有 NoUI/Accept CPU/ABI检查共{pe['calls']}调用、{sum(r['flows'] for r in pe['rows'])}流程通过。这些既有PE流程没有执行新 Preview 窗口，更没有运行原生 Windows/DSM/GDI。
- Pi 普通uid1000完成{len(pi['commands'])}命令、{len(pi['artifacts'])}个ARMv6 ELF，41个生产对象以O2编译、两份测试入口以O0编译，运行62个新绑定、9个私有模式、26个此前多页UI、96份保留生产参考比对、8个线程及8个错误/空页入口和25个已有绑定回归。SSH wait0、stderr为空，用时{read(pi_path.parent/'ssh-result.json')['seconds']:.2f}秒；目录 `{pi['remote_directory']}`。最终Pi的生产代码未新增O0/ASan证明；此前整份O2入口的旧修订保留为历史。没有root、真实USB、扫描START、服务、用户文档或VM操作。
- 源码包{package['files']}项，149个隔离方法、18份PE重建通过。归档{archive['bytes']}字节，SHA256 `{archive['sha256']}`；路径 `{package['path']}`，构建见[BUILD.md](BUILD.md)。不包含商业二进制、预编译PE或真实图像。

## 仍需完成

完整原共享ADF的来源/纸张模式决策、工作线程活跃时的预览/导出、完整界面和重扫提示、全部SDK/分配器/失败ABI、其他异常TWAIN状态及失败出队时机仍开放。RESET立即退休已知active lease，与原resident fixture保留active bitmap指针的策略不同，未声称等价。Windows原生、非敏感实扫、打印纸面/其他模式、WIA/内核、安装/卸载/回滚及GOAL.md其余要求也未完成。参见[remaining-gates.json](remaining-gates.json)。
'''
    (HERE/'REPORT.md').write_text(report)
    print(json.dumps(dict(result='written-final-matching-report',Pi=str(pi_path.relative_to(ROOT)),PE=str(pe_path.relative_to(ROOT)),package=str(package_path.relative_to(ROOT)))))
if __name__=='__main__':main()
