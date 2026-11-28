"""Write progress-window scope and receipts after current Pi/package completion."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(n):return json.loads((HERE/n).read_bytes())
def main():
 pi=read('pi-native/result.json');delivery=read('source-rebuild-result.json');original=read('original-results.json');pe=read('PE-progress-results.json');rows=[]
 for r in read('windows-results.json'):
  for name,item in r['artifacts'].items():
   if name.endswith('.ds'):rows.append('|'+r['kind']+' '+r['arch']+'|'+str(item['bytes'])+'|`'+item['sha256']+'`|'+str(item['unwind_records'])+'|')
 report=f'''# 原生扫描进度窗口与指示器

**进度窗口已接入绑定数据源；整个驱动未完成。** no-UI EnableDS 现在创建独立 modeless Win32 进度窗口，CAP_INDICATORS 决定显示或隐藏，取消按钮进入已有合作取消通道，真实 MEMORY 行传输和采集阶段提供进度消息。设置主窗口、预览与其余控件仍未实现，ShowUI=1 仍不能成功启用。候选没有在原生 Windows 中显示窗口或扫描文档。

## 原资源与消息行为

原 x86/x64 的 1019 进度资源字段一致：226×67 对话框单位，MS Shell Dlg 8pt，Cancel2、progress1026、text1027。独立 C 代码构建标准 DLGTEMPLATE，保留这些几何/样式/控件字段及原白底、绿色进度颜色，不复制 HP 位图、MFC 或 SDK 二进制。原资源及主设置窗口的核对见 [资源记录](original-dialogs.json)。窗口标题暂保留 Scanning Progress；原运行时应用名称标题、居中与其他本地化尚待实现。

0x40a 消息把低16位作为当前值、高16位作为总量；总量为零直接设置进度值，否则使用整数 current×100/total。消息处理更新原 Busy/Processing/Canceling 文字并请求激活窗口。大于16位的真实行计数先精确缩放，不引入 freestanding x86 的64位除法运行库。实际采集只在开始、处理及完成边界发消息，没有伪造中间扫描百分比；MEMORY 使用真实复制行数。

点击可见 Cancel 设置取消标志、显示 Canceling...，并通过新非阻塞入口向现有事件请求合作取消。Escape/WM_CLOSE 请求取消并隐藏窗口；窗口保留到后续 close/disable 收尾。重复点击不重复置位事件。worker 已结束时保留 GUI 取消标志，MEMORY 在原有行边界读取它。已有最后一行完成优先规则不变。绑定测试另覆盖实际窗口过程→取消事件→worker 早退→无图像/资源释放，三个新增场景均未进入 USB。

原事件顺序继续为设置后进度。绑定进度适配器调用 IsDialogMessageW，并保留原应用父窗口 WM_TIMER 的消费行为；消费事件的 TWMessage 清零，其他事件保留。MEMORY 的两个回调处理本窗口队列，最多64条/次，避免在逐行复制中无限处理消息。原实现遍历并派发所有线程消息；这项有界/窗口过滤差异、完整 MFC 重入行为和实际焦点/可访问性仍未验收。

CreateDialogIndirectParamW 会同步发送 WM_INITDIALOG，模板只在创建期间使用。IsDialogMessageW 已消费的消息不能再次 Translate/Dispatch；DestroyWindow 销毁 modeless 对话框且必须由创建线程调用。依据：[CreateDialogIndirectParamW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-createdialogindirectparamw)、[IsDialogMessageW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-isdialogmessagew)、[DestroyWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-destroywindow)、[PeekMessageW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-peekmessagew)。

MSG 的28/48字节布局按 [Microsoft Windows SDK头文件](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/WinUser.h)核对；其中 lPrivate 只在 _MAC 条件下存在，Windows 构建不添加该字段。

## 窗口、线程和页面所有权

窗口过程有独立的计数模块引用，在创建 common controls 或对话框前取得，和前阶段 worker/result/page 引用分别管理。CreateDialog 成功必须观察到本次 WM_INITDIALOG 与一致的 HWND。已知的可选进度创建失败释放引用后允许采集继续，保留原 optional progress 路径；矛盾或无法确认的创建结果保留引用、隔离并阻止开始采集。

共享核心新增可选窗口清理后端。CloseDS/DisableDS 先确认 worker 结束及页面成功释放，再销毁窗口、观察 WM_NCDESTROY、确认 DestroyWindow 成功返回，最后归还窗口引用并改变 Source 状态/owner。ENDXFER 归还 worker/page 引用时窗口可以继续存在。失败销毁或模块释放保留窗口引用、禁止重试、隔离 Source；清理失败不能把 owner/state 提前标为已关闭。窗口回调不在自身执行期间归还模块引用。合法同步 API 调用仍要求调用方持有自己的模块。

worker 只持有快照中的不可变 HWND 进度上下文并 PostMessage，不读写 GUI 对象。GUI 上下文、窗口销毁与资源查询在应用线程运行；创建/销毁和 worker 结束之间的约束由核心收尾顺序保证。真实 Windows 父窗口关闭、卸载重载和进程关闭仍待验收。

窗口创建/销毁和 MEMORY 观察回调期间设置私有 busy 标记，公开 Source 重入直接失败且不覆盖外层条件码；其余 DSM/事件适配器的已支持同步重入保留。新增创建、页面释放后销毁、逐行消息派发中的应用 CloseDS 重入检查，均不能提前改变 owner/state、释放页面或递归销毁窗口。这是独立实现的保护约束，不把原全线程消息泵的所有重入行为称为等价。

## CAP_INDICATORS

新增0x100b：默认1，GET/GETCURRENT 返回 BOOL/当前值，GETDEFAULT 返回1而不改当前值；RESET 在返回容器分配前保存1。SET 仅读 ONEVALUE、忽略 ItemType、按全部32位 Item 是否非零归一化。原读取失败仍返回 SUCCESS/CC0、不改变开关；独立实现保留这个行为，其他公开指针/owner/状态边界保持。支持列表分别从10/16/17扩到11/17/18项。

实际执行原 x86 0x1000b200..0x1000b29b 的160组消息，并对照当前 C 窗口过程的完整72字节输出；位置、返回值及原资源文字一致。进度条消息、窗口有效性、MFC caption/FromHandle 与激活 API 用替身。另执行117次原 CAP_INDICATORS GET/GETCURRENT/GETDEFAULT/SET/RESET 操作，包括不同 ItemType、全部32位、非ONEVALUE及null输入，当前公开入口的返回码/条件/容器逐字节一致。原 BOOL formatter 指令也执行；没有执行原 MFC 对话框、SDK、OS 或窗口。见 [原指令结果](original-results.json)和[原 UI 静态摘录](original-ui-review.txt)。这不证明完整原 UI 或原 x64 handler 行为。

## 本机、PE 与 Pi

35个窗口/消息/资源场景分别通过 O2 与 ASan/UBSan，含正常/隐藏/复用、真实 pthread 发消息、取消、事件路由、不重复派发、64条限制、未知创建/销毁/释放和核心页面→窗口→引用的清理顺序。大计数另有1024个独立64位算术对照。454个绑定 Win32 API 场景/构建及32个既有真实线程场景/构建通过。窗口/GDI/loader 均为 API 适配，不是实际 Windows。

当前 x86/x64 绑定 PE 在 CPU 中执行 {pe['total_calls']} 次入口/回调，含{pe['worker_callbacks']}次 worker 和{pe['dialog_callbacks']}次实际窗口过程：WM_INITDIALOG、WM_NCDESTROY、0x40a 均执行当前候选指令，核对 HWND/模板/callback/上下文全宽、参数类型、位置66/Processing文字/激活请求，分别管理窗口和 worker 引用。正常关闭及创建线程/事件/模块失败、worker释放引用失败均覆盖，栈、shadow space、保存整数/XMM和易失寄存器破坏检查通过。还在窗口创建期间拒绝10次应用 CloseDS 同步重入，并在6个仅窗口引用保留的场景执行真实窗口过程；调用方引用在正常公开调用前恢复。没有 USB 导入，见 [当前 PE 回执](PE-progress-results.json)。它不是原生窗口显示或 DLL 卸载验收。

既有51组原组件图对应204次完整传输、408帧、3,235,060字节及204幅 Native/FILE 独立解码，当前像素与缓存流和直接前阶段完全一致，见 [完整字节结果](capture-host/result.json)。

Pi ARMv6 uid1000 在 `{pi['directory']}` 完成617条命令，全部wait0/stderr空：两种构建的窗口35场景和异步32场景、原进度160/指示器117/DSM700向量重放，以及20个生产C单元加绑定测试的逐文件构建和454场景。取回8个ELF和89,476字节向量，与各自原向量逐字节一致。没有打开真实 USB、GDI/Windows或文档，没有修改服务、root调用或VM，未另取 Pi 图像。见 [Pi结果](pi-native/result.json)和[SSH终态](pi-native/ssh-result.json)。

首次 Pi 在新增测试的一行连续 if 上遇到 GCC12 的 -Werror=misleading-indentation。该进程已wait1终止，保留 [失败回执](pi-initial/ssh-result.json)与[诊断](pi-initial/ssh.stderr)。只补测试花括号，所有生产输入不变；新目录先通过612条命令的更正回归，保存在 before-reentry/pi-native；此后增加上述生产重入保护，并在另一个新目录跑617条当前回归。旧源码包已在本机通过67项检查，作为初版保存在 initial-source-package，最终包包含澄清版本。见 [精确更正](GCC-test-clarification.json)。新增 PE 重入检查初次把 DS_Entry 的16位返回值按32位验证，已按真实返回类型修正，记录保留；窗口过程仍检查完整 INT_PTR 返回。原指令首轮缺少 BOOL formatter 的白名单范围，核对其实际18字节分支/返回后允许执行，初始错误也保留。

## 构建与交付

14个交叉构建得到16个PE，4个DS变化、12个客户端/数学文件与直接前阶段逐字节相同。捕获源新增 COMCTL32 InitCommonControlsEx 和 USER32 dialog/message 导入；所有DS仍只导出 DS_Entry，x86无SSE寄存器，x64保留unwind。候选未安装、加载或原生运行。

|候选|字节|SHA-256|unwind|
|---|---:|---|---:|
{chr(10).join(rows)}

[当前源码包](delivery/m1136-twain-progress-source.zip)含121文件、{delivery['archive']['bytes']:,}字节，SHA-256 `{delivery['archive']['sha256']}`。独立解包重建16个当前PE全部字节一致，67项隔离方法通过。包不含 HP/SDK 二进制、凭据或文档；见 [BUILD.md](BUILD.md)与[重建结果](source-rebuild-result.json)。

主设置下一步的原指令研究已定位 New Scan/400ms自动预扫、Accept 与 Cancel 分支；192组 Accept 和16组 Cancel 包装指令已在有界 helper 替身下核对，见 [下一步原契约](settings-next/contract.json)。它们尚未接入生产 UI，不等于实际原设置窗口运行。

## 继续完成完整目标

主设置/预览/编辑与原控件、标题/居中/多语言，完整 SDK/CRT/对象/在线错误/多图，Windows x86/x64/DSM、实际窗口视觉/焦点/可访问性与取消断连恢复/卸载重载，确认非敏感纸张后的真实成图，WIA/内核/打印其余模式，以及安装卸载升级回滚和全范围验收仍开放。

扫描床原稿问题未获实际答复，本阶段未发START。只读 VM 仍为paused，见 [状态](windows-vm-status.json)；强制停止问题未获答复，未改变VM。目标保持“完成整个驱动的复刻”，本进度窗口增量不关闭完整驱动。
'''
 (HERE/'REPORT.md').write_text(report);print(json.dumps(dict(report='REPORT.md',archive=delivery['archive'],driver_complete=False)))
if __name__=='__main__':main()
