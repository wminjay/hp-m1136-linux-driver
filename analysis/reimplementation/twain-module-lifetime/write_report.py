"""Write the current stage report from completed, local receipts."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(name):return json.loads((HERE/name).read_bytes())
def main():
 delivery=read('source-rebuild-result.json');pi=read('pi-native/result.json');windows=read('windows-results.json');rows=[]
 for row in windows:
  for name,item in row['artifacts'].items():
   if name.endswith('.ds'):rows.append('|'+row['kind']+' '+row['arch']+'|'+str(item['bytes'])+'|`'+item['sha256']+'`|'+str(item['unwind_records'])+'|')
 report=f'''# 异步扫描的模块引用与资源生命周期

**本阶段已实现并通过本机、CPU 指令和 Pi 回归；整个驱动未完成。** 绑定前端在创建异步事件或线程前取得本模块的计数引用，在线程运行、未收集结果、应用持有页面或资源状态不明时保留它。只有线程及相关资源确认收尾，页面成功释放，才归还一次引用。原生 Windows 卸载行为尚未验收。

## 引用取得与释放

`twain_async_win32.c` 使用实际 worker 入口地址调用 GetModuleHandleExW，flags 为 FROM_ADDRESS4，不使用 PIN1 或 UNCHANGED_REFCOUNT2。该 API 默认增加模块引用计数，FreeLibrary 对应归还引用；这与只借用句柄的 GetModuleHandle 不同。依据：[Microsoft GetModuleHandleExW](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulehandleexw)、[Microsoft FreeLibrary](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-freelibrary)。成功任务不会永久固定模块。

引用先于快照、取消事件和线程存在。事件创建失败，或线程创建失败且事件成功关闭后，只有采集/GDI 所有权也确认空闲才回滚引用。GetModuleHandleExW 正常失败的 null 输出不创建资源；测试另外注入了失败却给句柄、成功却给 null 的矛盾输出，均在创建资源前拒绝。它们是防御性故障替身，并非声称真实 Windows 返回这些组合。

工作线程结束或 collect 成功只转交结果，不归还模块引用。私有 tw_async_backend 新增必需的 finish 回调；核心 drop_page 在确认异步任务结束并成功释放页面后才调用它。原生 finish 再确认 capture 没有设备、帧缓冲、源数据、输出页面或隔离资源，以及色表 reader 没有待释放 DC，然后清掉已退休快照并归还引用。新查询只读组件状态，不发起 OS 操作，也不重试旧句柄。

未知等待、句柄或页面释放失败、采集隔离、GDI DC 未解决及 FreeLibrary 失败保留引用和原 no-retry 状态。FreeLibrary 失败只尝试一次，后续调用不能绕过隔离再启动。空闲 finish 幂等，不产生额外 loader 调用。工作线程不卸载正在执行的自身模块，没有 TerminateThread。合法调用方仍须在同步调用 DS_Entry 或回调期间持有自己的模块引用；本机制没有改变这个 API 前提，也没有为尚未实现的 UI 窗口/类定义生命周期。

## 本机与当前 PE

32 个真实 pthread 场景分别在 O2 和 ASan/UBSan 下通过，覆盖取得引用、启动回滚、worker/结果/页面保留、取消、已知超时后收尾、重复两次扫描的平衡释放，以及资源未知时继续保留。provider 和 Win32 loader 是测试适配。450 个绑定 Win32 API 场景/构建通过，模块引用计数与 DSM 库引用、应用 DIB 所有权分别核对。

既有 51 组原组件图对应 204 次完整传输、408 帧、3,235,060 字节和 204 幅独立解码 Native/FILE 图。当前所有像素及缓存流与直接前阶段完全相同，见 [完整字节核对](capture-host/result.json)。这些是合成图，未扫描文档。

当前 x86/x64 绑定 PE 在 CPU 仿真中执行 74 次入口/回调，包括 4 次 worker 回调。模型在 worker 执行期间将调用方引用降到零，核对内部引用仍为一；同步调用前恢复调用方引用，结果/页面收尾后核对一次释放，FreeLibrary 故障则保留。还覆盖事件/线程创建失败和取得引用失败，检查全宽指针/句柄、typed DWORD、参数栈、易失寄存器破坏、非易失整数/x64 XMM、shadow space 与保护区。没有执行 USB 导入。这是引用计数和 ABI 替身，不是 Windows 的真实卸载/重载，见 [PE 回执](PE-module-results.json)。

14 个 Windows 交叉构建产出 16 个 PE。4 个 DS 改变，12 个客户端/数学文件与直接前阶段逐字节一致。绑定 DS 新增 GetModuleHandleExW 导入，FreeLibrary 沿用已有 loader 导入；所有 DS 仍仅导出 DS_Entry，x86 无 SSE 寄存器，x64 保留 unwind。候选未安装、加载或原生运行。

|候选|字节|SHA-256|unwind|
|---|---:|---|---:|
{chr(10).join(rows)}

## Pi 与可重建源码

Pi ARMv6 uid1000 在 `{pi['directory']}` 完成 538 条命令，全部 wait0/stderr 空：两种优化构建各 32 个真实线程场景，700 份既有原 x86/x64 DSM 通知/事件向量重放，以及 19 个生产 C 单元和绑定测试逐文件构建、450 个绑定场景。取回 4 个 ELF 和 70,000 字节原向量，向量逐字节不变，ELF 不依赖 HP/SDK 库。见 [Pi 结果](pi-native/result.json)与[SSH 终态](pi-native/ssh-result.json)。

本阶段 Pi 没有打开真实 USB、执行 GDI/Windows、访问文档、修改服务或操作 VM；没有另取 Pi 图像流。本机完整像素核对与先前阶段 Pi 图像证据分别保留。

[源码包](delivery/m1136-twain-module-source.zip)含 116 文件、{delivery['archive']['bytes']:,} 字节，SHA-256 `{delivery['archive']['sha256']}`。从独立解包源码重建 16 个当前 PE 全部字节一致，65 项隔离方法通过。包不含 HP/SDK 二进制、凭据或文档；见 [BUILD.md](BUILD.md)与[重建回执](source-rebuild-result.json)。

## 仍开放

真实设置/预览/进度界面，完整原 SDK/CRT/对象/编辑、多图及在线错误流程，原生 Windows x86/x64/DSM、真实 DLL 卸载/重载/进程关闭与取消断连恢复，确认非敏感纸张后的实际成图，WIA/内核/打印其余模式，以及安装卸载升级回滚与全范围验收仍未完成。

扫描床测试纸问题未获实际答复，本阶段未发 START/获取图像。只读 Windows VM 状态仍为 paused，见 [状态记录](windows-vm-status.json)；强制停止问题也未获答复，未改变 VM。目标继续为“完成整个驱动的复刻”。
'''
 (HERE/'REPORT.md').write_text(report);print(json.dumps(dict(report='REPORT.md',source_archive=delivery['archive'],driver_complete=False)))
if __name__=='__main__':main()
