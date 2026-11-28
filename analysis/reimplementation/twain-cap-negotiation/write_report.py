"""Render the stage report from completed local and Pi receipts."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(p):return json.loads((HERE/p).read_text())
def main():
    pi=read('pi-native/result.json');receipt=read('pi-native/ssh-result.json');ref=read('original-reference-results.json');bundle=read('source-rebuild-result.json');pes=read('pe-audits.json')
    assert pi['result'].startswith('PASS') and receipt['ssh_wait']==0
    pe_rows='\n'.join('| '+r['path']+' | '+str(r['bytes'])+' | '+r['sha256']+' |' for r in pes)
    elf_rows='\n'.join('| '+n+' | '+str(r['bytes'])+' | '+r['sha256']+' |' for n,r in sorted(pi['artifacts'].items()))
    text=f'''# TWAIN 参数协商、RESET 与尺寸缓存增量

本轮修正当前独立 TWAIN 核心的既有参数语义，并通过共享核心进入已绑定/未绑定的两个 Windows 前端。**没有完成 S06 或整个驱动；没有执行 Windows PE、真实 USB、扫描 START、服务变更或虚拟机操作。**

从 `twain-units-compat/current-source-pins.json` 的 510 项输入开始，15 项原有文件修改前保存快照，新增两个专项测试源。前一阶段记录保持原状。当前源索引为 512 项，495 项既有输入保持一致。实现为独立 GPL-2.0-or-later C；公开 TWAIN 打包结构和不可变采集请求没有改变，缓存字段仅进入内部 source 状态。

## 本轮行为

| 能力/动作 | 当前行为及原代码依据 |
|---|---|
| Compression/PixelType/XferMech/BMP/BitDepth 读取 | GET/GETCURRENT/GETDEFAULT/RESET 均返回 INT16 枚举；显式 ONEVALUE 不覆盖该家族；DefaultIndex 与 CurrentIndex 分开。`10018230`/各 getter |
| X/Y 分辨率读取 | FIX32 枚举分别使用 X/Y 当前槽；GETDEFAULT 保留当前索引，默认 150；`10017f20`/`10017fb0` |
| PixelType SET/RESET | 只写像素槽；不再借用 UI helper 同步位深。API `10018490→100181b0`，UI helper 另为 `10018040` |
| BitDepth SET/RESET | 1 写槽并强制 BW；8 只写槽；24 强制 RGB 而保留位深槽；RESET 只恢复槽 24。`10017c90`/`100172a0` |
| DPI SET/RESET | SET 任一轴同步两轴；RESET 只恢复命名轴到 150。`10017dc0`/`10017e20`/`10017340`/`10017370` |
| RESET 与分配 | 状态先改变、再申请返回容器；分配或锁定失败不撤销 RESET；独立实现仍安全返回错误并释放自己的分配 |
| 整数 SET | Compression/Pixel/Xfer/BMP/BitOrder 忽略 ONEVALUE ItemType，消费低 16 位；BitDepth 校验完整 32 位；支持原 8/16 位有符号枚举读取 |
| 分辨率 SET | ONEVALUE 忽略 ItemType；枚举为 FIX32、最多 40 字节；保留 `100242ec` 的 **CurrentIndex×2 字节**读取异常，而非标准的 ×4 |
| 物理尺寸 | 初始化和单位 SET/RESET 刷新缓存；状态 4 的失败单位 SET 也刷新；DPI SET/RESET 与尺寸 GET/RESET 不刷新。`10016ee0`/`1001a0a0` |
| CAP_XFERCOUNT | 初始/默认/RESET -1；接受 -1/0/1，其余值及 ONEVALUE 读取失败被成功忽略；GET 的 INT16 与 RESET 的 UINT16 区别保留；平板采集仍一页 |
| QuerySupport | 已配置前端返回 FAILURE/CC0，不分配、不修改容器；原 DS_Entry 只分派消息 1/2/3/6/7，没有消息 8 分支 |
| SupportedCaps/只读设置 | 当前能力子集的 GET/CURRENT/DEFAULT 返回数组，RESET 不支持；设置物理尺寸和 UICONTROLLABLE 返回 CAPUNSUPPORTED13 |

单位容器的显式选择/应用进程前缀政策沿用上一阶段。未启用可配置设置的旧固定快照原型保留其单独的既有契约，不能把它的 QuerySupport 扩展当成原驱动行为。

## 原代码对照的范围

原材料：`{read('original-source.json')['path']}`，SHA-256 `{read('original-source.json')['sha256']}`。`original-selected.c`、`original-selected.asm`、`original-bounded.asm` 和 `dispatch-evidence.json` 保留静态依据与已知差异。

Unicorn {ref['unicorn_version']} 仅在登记的 x86 函数范围内解释执行；每次调用限制指令数/时间并拒绝越出范围。原 SET/RESET、整数/FIX 解析、枚举查找、物理尺寸数学、memcpy 和 cookie 检查实际执行。只替换输入的 GlobalLock/Unlock、容器构造与诊断格式/日志；没有执行原分配器或使用 Windows PE 加载器。这不是 Windows/FPU 硬件或实际 USB 证明。

- **153 个会话、4,284 次操作、5,508 次原函数入口调用**；每次比较 RC/CC、返回描述及九个状态值。
- 2,180 次读取构造中，**525 份原枚举按当前支持范围投影**：移除未实现 palette3、2400/4800/9600/19200 DPI。独立枚举没有宣称支持这些功能。其余 1,655 次读取描述完全相同，2,104 次 SET 的返回/状态亦一致。
- `original-raw-vectors.bin` 保留原始宽列表；`original-projected-vectors.bin` 与 `core-vectors.bin` 在该投影规则下完全相同。每份 {ref['bytes']:,} 字节，共 4,284 个 104 字节记录。
- 支持范围结果 SHA-256：`{ref['core_sha256']}`；未投影原记录 SHA-256：`{ref['original_raw_sha256']}`。

分配失败单独由独立实现测试；原构造器失败时的忽略返回行为没有运行验收。原 enum 高位/截断/越界索引不复现，独立实现检查完整计数与索引。PixelFlavor/PlanarChunky setter 的原始空地址读取只静态确认，既不运行也不复制该崩溃；现有逻辑零值处理仍是差异。

## 本机与绑定链路

最终 **26 项**本机方法通过，覆盖优化、ASan/UBSan、既有黑白/亮度/单位/文件/内存/原生位图和区域数值回归；新专项有十组协商/失败场景。最初回归发现旧 native fixture 仍假设 GETCURRENT 是 ONEVALUE，已改成独立解析枚举并验证 GETDEFAULT 当前值，最终通过。

实际绑定 DS/USB/ASP/行重组代码以 fake Win32 API 运行 **30 个场景**。新增 reset-axis：SET300→RESET X，观察 X150/Y300；ENABLE 在 USB 打开/调用/START 前失败；RESET Y 后恢复正常 150 合成采集。不等轴成图仍未实现，没有用推断尺寸或重标 DPI 掩盖差异。

## 当前 Pi 结果

普通 uid1000 ARMv6/32 位，目录 `{pi['directory']}`；SSH wait0，stderr0，耗时 {receipt.get('seconds', receipt.get('elapsed_seconds', '见 ssh-result.json'))}。一次主验证包含 **42 条子命令**，全部 wait0/stderr0：专项 O0/O2、既有单位/参数/黑白回归、30 绑定场景及共享库构建。

当前 `.so` **实际由 ctypes 加载**，重放相同 153 会话/4,284 次操作。取回 {ref['bytes']:,} 字节向量，与本机及原代码支持投影结果逐字节相同。七份 ELF 已取回，仅依赖 libc（完整动态依赖见最终核验）。没有 sudo、实际 USB、文档读取、服务修改或 Windows 操作。

| Pi 文件 | 字节 | SHA-256 |
|---|---:|---|
{elf_rows}

## Windows 构建与源码交付

四个 DS 和两个诊断 EXE 均为 x86/x64 候选，**未执行**；x64 三文件分别有 54/27/3 条展开记录，不依赖 CRT。首轮构建因尚未建立输出父目录而在编译前退出；补齐目录后四组成功，诊断保留在 `windows-initial/`。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
{pe_rows}

源码包：[m1136-twain-cap-negotiation-source.zip](delivery/m1136-twain-cap-negotiation-source.zip)，**59 文件、{bundle['archive']['bytes']:,} 字节**，SHA-256 **`{bundle['archive']['sha256']}`**。不含原二进制、生成 PE/ELF、凭据、固件或扫描图像。六 PE 从该包源码逐字节复建一致，**28 项**隔离方法通过。`BUILD.md` 给出依赖、构建命令和行为限制。

## 未完成与边界

原完整 palette/11 档 DPI 插值、17/16 项以外能力、对比度/缩放/预览/完整编辑、不等 X/Y 实际成图、DSM/原 UI/所有状态与错误仍开放；分配失败、恶意索引与原空读的安全差异已明确。高 DPI 和大页仍受当前预算约束。

没有新的物理图像或 Windows 执行，不能关闭真实独立扫描、Windows 安装/加载、spooler/COM/USB/WIA、内核/旧系统、SDK/UI/本地化/安装升级回滚或完整驱动目标。扫描测试页是否可用与虚拟机强制停止仍待既有明确答复，本轮没有代替用户作答或采取相关操作。

`GOAL.md`、实现 README 与全范围矩阵仅加入本轮增量，完整目标继续 active。
'''
    (HERE/'REPORT.md').write_text(text)
    print('Wrote completed capability increment report')
if __name__=='__main__':main()
