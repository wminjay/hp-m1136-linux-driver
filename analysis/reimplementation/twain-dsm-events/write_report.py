from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(n):return json.loads((HERE/n).read_bytes())
def main():
 delivery=read('source-rebuild-result.json');pi=read('pi-native/result.json');reference=read('original-reference-results.json');windows=read('windows-results.json');rows=[]
 for row in windows:
  for name,item in row['artifacts'].items():
   if name.endswith('.ds'):rows.append('|'+row['kind']+' '+row['arch']+'|'+str(item['bytes'])+'|`'+item['sha256']+'`|'+str(item['unwind_records'])+'|')
 report=f'''# DSM 通知、事件分派与同步重入接线

**本阶段已完成并验证；整个驱动未完成。** 两个生产前端现在通过原 DSM_Entry 契约通知应用，替换此前仅在 TW_EVENT 中合成 ready 的做法。事件条件码/返回值和 DisableDS 的5..7状态范围已修正。当前采集仍同步；真实设置/预览界面和异步扫描线程尚未实现，不将本阶段称为完整 EnableDS 或 UI 等价。

## 现在的行为

OPENDS 复制完整156字节应用身份。每次通知的源/应用身份使用稳定栈副本，加载 TWAIN_32.DLL、解析 DSM_Entry，按 source→application、DG_CONTROL/DAT_NULL/MSG_XFERREADY 或 MSG_CLOSEDSREQ 调用，最后 FreeLibrary 一次。加载失败不继续，解析失败仍释放模块，DSM 返回非0不作为成功；不自动重试或重置 TWAIN 条件码。

MSG_PROCESSEVENT 在 DG/DAT/状态分派及条件码清零之前处理，外部 owner 仍先拒绝。0x108a 先进入state6，再通知 DSM，返回 NOTDSEVENT 并保留 TWMessage；设置回调先于进度回调，消费时才写 TWMessage0/DSEVENT，其余消息保留原值/NOTDSEVENT。原条件码在没有实际嵌套调用改变它时保留。原设置焦点、菜单、子窗口导航等 MFC 处理不是本适配器的实现内容；两个前端目前未提供真实界面处理器。

成功的无界面采集在这两个前端进入state6，随后向应用父窗口投递0x108a，应用常规 PROCESSEVENT 转发触发 DSM 通知。此前私有0x8136不再合成 XFERREADY。未注册 DSM 后端的可移植私有 provider 仍保留 legacy is_event 测试入口。

新私有 tw_source_notify 可供后续 UI/工作线程使用。XFERREADY 在调用 DSM 前置state6，即使通知失败也保留该状态。成功 CLOSEDSREQ 只标记同一仍开放的会话；会话代次防止 DSM 同步回调关闭并重开后误标新会话。通知/事件回调可在同一线程串行重入公共入口；图像获取、释放和存储回调继续禁止重入。页面未知所有权禁止发起私有通知，NULL事件安全拒绝，不复现原无效解引用。

DisableDS 按原处理器接受state5/6/7。已确认持有的页面释放一次，再回state4；释放失败继续 quarantine/no-retry。公开 TWAIN 结构、tw_page、48字节私有扫描请求保持；追加内容仅在独立 Source 私有结构。

原无界面 EnableDS 会启动工作线程并在其完成前返回，扫描错误/离线/取消还会影响后续传输及关闭通知。目前独立 provider 仍同步获取成功后才发送 ready，ShowUI 继续未实现。因此本阶段不证明完整异步会话、实际对话框、进度消息泵或采集错误通知等价。

## 原指令与当前二进制

实际取得的原 x86 DS_Entry 事件分支、NotifyXferReady/NotifyCloseDSReq 共620例通过；原 x64 两个通知函数80例通过。覆盖state4..7、不同DG/DAT、0x108a/旧私有消息/普通事件、设置/进度消费顺序、外部 owner、加载/符号失败、DSM三种返回以及已有关闭标志。

比较100字节规范化结果：返回/条件、状态、TWMessage、关闭标志、模块加载/符号/DSM/释放计数、处理器顺序、完整身份校验、owner与32个保护字节。原 x86 向量62,000字节 SHA-256 `{reference['architectures'][0]['sha256']}`；原 x64 向量8,000字节 SHA-256 `{reference['architectures'][1]['sha256']}`。原来源、执行范围和摘要见 [指令审计](instruction-audits-original.json)，输入见 [x86案例](events-cases-32.json)及[x64案例](events-cases-64.json)。

MFC环境状态、对话框实际消费/焦点导航、诊断、Windows Loader/DSM 采用明确替身。原 x64 通知的镜像写入只允许state/关闭标志；未把完整DS事件入口、SDK获取或Windows运行算为已执行。见 [原执行回执](original-reference-results.json)。

当前真实 unbound x86/x64 PE 在 CPU 仿真中执行72次公开入口：OPENDS/身份查询、坏值条件码、重复ready、STATUS/PENDING、未消费事件和CLOSEDS。实际 LoadLibrary/GetProcAddress/DSM/FreeLibrary 调用的参数、全宽句柄与高地址身份指针均核对；导入故意破坏易失寄存器，检查整数非易失寄存器、x64 XMM6..15、stdcall清栈、shadow space、对齐和栈保护。应用打开后修改原身份缓冲区，DSM仍收到打开时副本。加载/符号/DSM失败分支同样运行。见 [当前 PE 回执](PE-event-results.json)。这是 CPU 与导入替身验证，不能代替原生 Windows/DSM。

独立 C 有23组通知、事件、重入、关闭及所有权案例，O2/ASan/UBSan通过；另有24个完整事件缓冲检查。绑定采集450场景/构建通过并实际调用新 DSM 适配器。204次完整传输/408帧及204幅原生/文件独立解码通过；全部3,235,060线字节与前一内存传输阶段完全相同，旧原色表/索引/图像向量未改。见 [当前绑定结果](capture-host/result.json)。

## Pi 与交付

Pi ARMv6/32位 uid1000 在 `{pi['directory']}` 执行475条编译/测试命令，全部 wait0、stderr空。23组 C 测试在O0/O2运行，共享库重放620+80份原向量，当前18个生产C单元加绑定测试按文件编译后运行450场景。四个实际 ELF 和两组70,000字节结果已取回，逐字节等于原指令规范化向量。此阶段未重新取回Pi图像流；前阶段图像证据保留，当前完整像素流核对在本机运行。另有一次只读进度查询。没有sudo、真实USB/GDI、服务、用户文档或Windows/VM变更。见 [Pi结果](pi-native/result.json)和[终态SSH回执](pi-native/ssh-result.json)。

Windows共14个构建/16个PE，4个DS改变、12个客户端/数学DLL与直接前阶段字节一致。DS仅导出DS_Entry，新增3项Kernel32 Loader导入；x86解码无SSE寄存器，x64保留unwind。没有安装、加载或在原生Windows运行。

|候选|字节|SHA-256|unwind|
|---|---:|---|---:|
{chr(10).join(rows)}

[源码包](delivery/m1136-twain-dsm-source.zip)含112文件、{delivery['archive']['bytes']:,}字节，SHA-256 `{delivery['archive']['sha256']}`。从独立解包重建16个当前PE均逐字节一致，63项隔离方法通过；仅含公开独立源码和许可，不包含HP/SDK二进制、凭据或用户文档。详见 [BUILD.md](BUILD.md)及[源码回执](source-rebuild-result.json)。

首次 freestanding 交叉链接暴露大型结构赋值引入 memcpy，已改用既有显式复制，保持无CRT依赖；失败构建留存。原x64参考范围漏了加载失败的诊断尾部，按实际指令补至函数尾，初次记录保留。首次当前PE检查曾初始化x86不可用的XMM8..15而产生工具警告，已只在x64检查该寄存器集合并干净重跑。Pi首次GCC严格构建拒绝测试循环缩进，已加明确花括号，保留终态失败，修正源码后另建目录重跑；没有执行失败产物或盲重放设备动作。初始源码包曾把24个缓冲检查误写48，当前已随修正源码包更正并完整重建/回归。

## 未完成范围

真实设置/预览/进度UI、原 EnableDS 工作线程与异步取消/错误/关闭通知和资源生命周期、完整SDK/CRT/对象/编辑、原生Windows x86/x64和DSM、非敏感实扫、WIA/内核/打印剩余模式及恢复、安装卸载升级回滚与全范围验收仍开放。此修正不关闭完整S06或整个驱动。

用户尚未确认扫描床上的非敏感测试纸，本阶段没有START/图像获取。只读VM查询仍为paused，见 [状态观察](windows-vm-status.json)；没有强制停止、恢复或绕过容器权限。目标仍为“完成整个驱动的复刻”，不降低为仅完成当前通知组件。
'''
 (HERE/'REPORT.md').write_text(report);print(json.dumps(dict(report='REPORT.md',source_archive=delivery['archive'],driver_complete=False)))
if __name__=='__main__':main()
