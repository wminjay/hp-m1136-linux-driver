from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(n):return json.loads((HERE/n).read_bytes())
def main():
 delivery=read('source-rebuild-result.json');pi=read('pi-native/result.json');timing=read('pi-unit-timing/result.json');windows=read('windows-results.json');rows=[]
 for row in windows:
  for name,item in row['artifacts'].items():
   if name.endswith('.ds'):rows.append('|'+row['kind']+' '+row['arch']+'|'+str(item['bytes'])+'|`'+item['sha256']+'`|'+str(item['unwind_records'])+'|')
 report=f'''# 异步绑定采集、结果快照与合作取消

**本阶段主链路已接通并验证；整个驱动未完成。** 绑定前端的 EnableDS 现在启动独立 worker 后返回state6，不再阻塞到整张图像完成。worker持有私有 Source 和请求，应用线程确认线程结束后才接管页面、调色板及转换缓存并通知DSM。真实设置/预览/进度界面、原生Windows和实扫仍开放。

## 实现与所有权

绑定前端在fresh state3注册 tw_async_backend。EnableDS 先做已有请求/内存预算校验、初始化色表，创建匿名手动复位取消事件和1MiB栈线程。创建失败返回原启动失败条件23；无法确认事件关闭则保留未知所有权。可移植旧provider与无后端的unbound前端继续原同步路径。

worker复制 Source 后使用state4/acquiring快照，独自调用capture_win32_acquire及原USB/图像管线。它不写应用线程正在使用的Source。USB正常结束仍在worker发布前释放/关闭；页面堆存储随后可由应用线程释放。色表转换缓存即使在一次干净的后续编辑失败前更新，也随已结束的快照发布，保留此前规则。

完成消息0x108a携带会话/扫描代次。旧消息不能发布新任务，重复消息不重复通知ready。PostMessage可能早于线程退出，收到有效消息后仍要等待线程终态、关闭线程及取消事件，然后读取快照。正常完成的页面再次验证，应用线程只复制page/palette/caches；DSM重入看到完整状态。未结束时不读结果、不给空白图或猜测完成。

CloseDS/DisableDS/RESET/ENDXFER对活动worker合作取消：只成功置位一次事件，等待最多5秒。已知仍存活的线程保留并可在稍后同一任务上继续收尾，不重启获取。失败等待、未知句柄关闭、带脏输出的失败、页面释放失败继续quarantine/no-retry。没有TerminateThread。原关闭API失败不表示可卸载DS；调用方须在worker/页面/不确定资源存续期间保留模块，自持模块引用和原生卸载/恢复仍待验收。

采集在分配前、协议命令/帧边界及编辑前后检查取消，由发起USB操作的线程调用已有ac_cancel。未从另一线程硬停在途请求。若一个请求尚未返回，5秒关闭等待可以到期；原owner继续已有有界等待/取消/确认路径，不能提前释放缓冲或报告线程已结束。计算期间的取消也按边界合作处理。

干净的失败/取消不发布图像；后续图像传输返回CANCEL/CC0并请求CLOSEDSREQ，获取诊断可从STATUS读取。异步Pending GET有最多5秒等待，仍在运行时返回失败并保留worker；已完成页面返回FFFF。ENDXFER在没有后续页面时进入state6并请求关闭，RESET进入5。内部对比度/色表选择允许没有获取、页面或未知所有权的idle state6，供原ENDXFER后重新启用的控件使用。

原Pending GET会继续等待，原worker也可直接从工作线程调用DSM，并按扫描结果/在线/取消条件决定通知。这里采用有限等待、固定完成消息和应用线程发布。完整在线/错误/多图/SDK/UI行为尚不等价。原函数的静态依据见 [原流程核对](original-async-review.json)和[摘录](original-async-review.txt)；本阶段没有执行原硬件获取/SDK/线程/窗口，既有受限DSM指令证据不扩大为这些行为的证明。

## 验证

新C测试在真实pthread线程上运行22个场景，O2和ASan/UBSan通过：快照隔离、设置/foreign拒绝、回调重入、旧/重复消息、提前关闭/禁用/重置/结束、合作取消、超时后终态收尾、通知早于退出、干净/脏错误、post失败及事件/线程/释放失败。生产Win32 API由测试适配，获取provider为合成图，不是USB。

450个绑定Win32 API场景/构建通过。其worker调度是可控替身；真正并发另由上述pthread场景覆盖。51组既有原组件图对应204次完整传输、408帧、3,235,060字节，204幅原生/文件图独立解码通过；全部像素/缓存流与直接前阶段字节相同，详见 [绑定结果](capture-host/result.json)。

当前x86/x64绑定PE在CPU仿真中执行42次公开入口/线程回调，包括2次实际worker回调。验证创建线程参数、1MiB栈、事件创建/线程创建失败、已置位取消事件下的早期退出、带代次完成、一次发布、后续取消/关闭通知和句柄清理，检查全宽句柄/指针、参数栈、易失寄存器破坏、非易失整数及x64 XMM、shadow space和保护区。未调用USB导入，见 [PE回执](PE-async-results.json)。这是CPU/导入替身检查，不是原生Windows。

初版绑定测试在ENDXFER后仍假定内部选择器只能idle4/5；原流程回state6并重新启用设置窗口，现将无获取/无持有页面的内部编辑扩到6，public能力SET规则不变，完整回归已通过。首个CPU检查误把x64 DWORD flags的未使用高32位也当作有效参数，按实际ABI只核对低32位后通过；初始记录保留。

超时测试本身曾把收到posted通知当作线程终态，虽初次均通过仍有竞态。只把该测试的重试前观察改为等待真实done，生产代码未变。其前后文本/摘要见 [更正记录](timeout-test-timing-change.json)，源码包和当前测试均含修正版本。

## Pi、构建和源码

Pi ARMv6 uid1000主回归在 `{pi['directory']}` 完成518条命令，全部wait0/stderr空：O0/O2实际线程场景、700份既有x86/x64通知/事件原向量重放，以及19个生产C单元和绑定测试的逐文件构建、450场景。取回4个ELF和70,000字节向量，后者与既有原向量完全相同。物理USB、GDI/Windows、服务、VM及文档均未访问或修改。见 [主结果](pi-native/result.json)和[SSH终态](pi-native/ssh-result.json)。

测试竞态更正后，另在 `{timing['directory']}` 只重编/重跑受影响O0/O2的22个真实线程场景，共46命令、2个ELF，均通过。该次所有生产输入与主回归完全相同，只有测试C文件变动；未重复不受影响的绑定构建。见 [当前线程测试](pi-unit-timing/result.json)。本阶段未重新取回Pi图像流；本机完整像素核对和先前Pi图像证据分别保留。

Windows14个构建共16个PE，4个DS改变、12个客户端/数学DLL与直接前阶段逐字节一致。绑定DS新增CreateThread/SetEvent导入，所有DS仍只导出DS_Entry；x86无SSE寄存器，x64保留unwind。候选未安装、加载或原生执行。

|候选|字节|SHA-256|unwind|
|---|---:|---|---:|
{chr(10).join(rows)}

[源码包](delivery/m1136-twain-async-source.zip)含116文件、{delivery['archive']['bytes']:,}字节，SHA-256 `{delivery['archive']['sha256']}`。独立解包重建16个当前PE全部字节一致，65项隔离方法通过。包不含HP/SDK二进制、凭据或文档，见 [BUILD.md](BUILD.md)与[源码回执](source-rebuild-result.json)。

## 仍未完成

实际设置/预览/进度UI与原控件/焦点/菜单行为，完整SDK/CRT/对象/编辑/多图与在线错误流程，原生Windows x86/x64/DSM、DLL生命周期、取消/断连/恢复，确认非敏感纸张的实际图像，WIA/内核/打印其他模式、安装卸载升级回滚及全范围验收仍开放。不能以这些模型、CPU或Pi线程结果关闭整个驱动。

扫描床测试纸尚未获确认，未发START/获取图像。只读VM状态仍为paused，见 [观察](windows-vm-status.json)；强制停止问题未获回复，不作VM操作。目标保持“完成整个驱动的复刻”，下一步继续真实界面与完整平台/生命周期验收。
'''
 (HERE/'REPORT.md').write_text(report);print(json.dumps(dict(report='REPORT.md',source_archive=delivery['archive'],driver_complete=False)))
if __name__=='__main__':main()
