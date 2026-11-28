from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(n):return json.loads((HERE/n).read_bytes())
def main():
 original=read('original-reference-results.json');host=read('capture-host/result.json');delivery=read('source-rebuild-result.json');pi=read('pi-native/result.json');windows=read('windows-results.json');rows=[]
 for row in windows:
  for name,item in row['artifacts'].items():
   if name.endswith('.ds'):rows.append('|'+row['kind']+' '+row['arch']+'|'+str(item['bytes'])+'|`'+item['sha256']+'`|'+str(item['unwind_records'])+'|')
 report=f'''# TWAIN MEMORY 行宽、HGLOBAL 和逐行取消

**本阶段修正已通过；整个驱动未完成。** 共享核心和两个前端现在按原 MEMORY 行传输返回四字节行宽，接受指针及应用所有的 HGLOBAL，保留调用方填充。新增串行进度/取消观察入口，为后续 UI 接线准备。此阶段未扫描、未运行原生 Windows、未改服务或虚拟机；真实 UI/预览及异步扫描仍未实现。

此前 Gray/RGB 直接暴露私有快照行宽，index8 返回紧密行，仅接受 flags9 指针；还会按 XferMech 拒绝 MEMORY 请求。现已改为按公开输出行宽计算容量、计数和偏移，去除原处理器不存在的机制检查。公开 TWAIN 结构、tw_page 和48字节请求布局保持，私有 Source 追加观察适配器。

Gray8、RGB24、Palette8 每行只复制逻辑像素，输出行尾沿用调用方原值；BW1 复制整个对齐行，含生产者填充。BytesWritten 包含行尾间隔。RGB 快照本来是 RGB，对应原驱动把 SDK BGR 行换成 RGB 的结果；index8 不展开色表。私有快照有额外行间字节时不会泄漏到公开输出。

有效参考位8/16分别选指针/HGLOBAL，所有者位不决定分支。每次句柄传输通过既有后端 lock/unlock 各一次，不申请或释放应用缓冲区。锁失败返回 LOWMEMORY，保留页面和行游标；无 lock/unlock 时同样拒绝。双重或缺失参考位、坏容量及与源像素重叠仍安全拒绝。原双位路径可能不配对解锁、坏锁结果可能解引用，这些畸形/未定义行为不照搬；非空缓冲区仍要求调用者提供有效声明容量。

私有 tw_source_enable_memory_control 只允许新 state3 注册一次。cancelled 在每行之前检查，progress 在复制后报告累计行数。中途取消保留公开部分计数并释放页面一次；释放失败继续保留现有 quarantine/no-retry 规则。最后一行的 progress 刚触发取消时仍返回 XFERDONE。观察函数必须正常返回、保持源/页面且不重入公共入口，不提供硬取消或消息泵。

正常完成沿用现有独立快照所有权，等 ENDXFER/reset/close 释放；原行处理器会立即删除其 SDK bitmap。此私有生命周期差异已明确保留，本阶段不把它称为完整 SDK/会话等价。

## 原指令和独立结果

实际读取的原 x86 M1130.ds SHA-256 为 `{read('instruction-audit.json')['sha256']}`。执行 FUN_10020ed0 的行传输、GetViewPerspective 分支、FUN_10023db0 RGB 交换和 FUN_10022380 进度辅助；FUN_10022320 在无设置窗口条件下实际执行。范围和摘要见 [instruction-audit.json](instruction-audit.json)。[外层处理器指令](wrapper-instructions.txt)只作静态核对，未执行整个外层 DS。

SDK LBuffer 构造/锁定、GetWidth/GetHeight/GetRow/视角、bitmap 清理、HGLOBAL、受限 memcpy 和消息泵采用明确存储替身。两种视角供应相反物理行，原指令选择后均对应同一顶向下图。RGB 替身提供 BGR 行，实际原交换循环生成 RGB。state7 按外层模型规范化，不能把它当作整条 DS_Entry/SDK C++/Windows 已执行。

192 流、215 调用全部与公共核心逐字节一致，包含返回值/条件、26字节传输头、flags/容量、锁/解锁次数、进度次数、模型 state7 和完整带32保护字节的应用缓冲。覆盖四种像素、1/3/7/8/9/17及大宽度、两种视角、指针/句柄、所有者位、16KiB及非整行容量、4097行跨块、初始/中途/最后一行取消。未用原程序执行坏指针或锁失败路径。

原规范化向量 {original['bytes']:,} 字节，SHA-256 `{original['sha256']}`，详见 [192流输入](memory-cases.json)和[原执行回执](original-reference-results.json)。独立 C 有18组对齐/句柄/失败/取消/生命周期检查，O2 与 ASan/UBSan 通过；Pillow 独立解码四种像素×七宽度×两参考，共56幅合成图。

绑定采集的450场景/构建通过，新增51个索引句柄场景和Gray/RGB/BW句柄路径。51组原组件图像对应204次完整传输命令、408帧、{host['bytes']:,}线字节；原生/文件204幅图经 Pillow 解码，MEMORY 比较所有索引与调用方填充，两份公开缓存也全量比较。此前153个命令保留，补51个 HGLOBAL MEMORY；原 frozen 色表/索引/图像向量未改。见 [绑定结果](capture-host/result.json)。

## Pi 和交付

Pi ARMv6/32位 uid1000 在 `{pi['directory']}` 运行474条测试编译/执行命令，全部 wait0、stderr空。18组 C 测试运行 O0/O2；共享库重放192流/215调用；当前绑定代码按源文件编译并运行450场景。4个实际 ELF 和所有传输流已取回，内存向量及204份传输流与 Mac 完全相同，取回后再次解码204幅原生/文件图。另有一次只读进度查询。没有 sudo、真实 USB/GDI、服务、文档或 Windows/VM 变更。见 [Pi结果](pi-native/result.json)和[终态 SSH 回执](pi-native/ssh-result.json)。

Windows 共14个构建/16个 PE，4个 DS 改变、12个客户端/数学 DLL 与直接前阶段字节一致。DS 仍只导出 DS_Entry；x86 解码未见 SSE 寄存器，x64 保留 unwind。候选未安装、加载或在原生 Windows 运行。

|候选|字节|SHA-256|unwind|
|---|---:|---|---:|
{chr(10).join(rows)}

[源码包](delivery/m1136-twain-memory-source.zip)含108文件、{delivery['archive']['bytes']:,}字节，SHA-256 `{delivery['archive']['sha256']}`。仅依赖公开源码和系统构建工具，不含原 HP/SDK 二进制、凭据或文档。从独立解包重建16个当前 PE 均逐字节一致，60项隔离方法通过。构建方法见 [BUILD.md](BUILD.md)，完整回执见 [source-rebuild-result.json](source-rebuild-result.json)。

文档曾把4×7×2个独立解码误写为112，现修正56；只更正源码包 BUILD 文档及清单，全部已编译/测试 C/Python 字节保持。初始包和[更正记录](decode-count-correction.json)保留。首次 PE 比较适配器沿用更早 indexed-frame 路径，已改为直接前阶段 twain-indexed-capture 并重核；两次记录保留，不用旧阶段冒充当前。

## 尚未完成

真实设置/预览 UI、ShowUI 会话与 DSM 通知、异步采集/取消/资源生命周期、完整 ApplyScanEdits/ColorRes/SDK ABI/CRT/对象行为、Windows x86/x64、非敏感实扫、WIA/内核/打印其他模式及恢复、安装卸载升级回滚与全范围验收仍开放。已有独立打印实机证据不代替这些缺口。

扫描床非敏感测试纸的确认仍待用户回答，本阶段没有 START 或图像获取。只读查询 Windows VM 仍是 paused，见 [状态观察](windows-vm-status.json)；此前强制停止问题未获回答，不作 VM 操作或绕过容器权限。目标继续保持“完成整个驱动的复刻”，不将组件进展标为整个驱动完成。
'''
 (HERE/'REPORT.md').write_text(report)
 print(json.dumps(dict(report='REPORT.md',source_archive=delivery['archive'],driver_complete=False)))
if __name__=='__main__':main()
