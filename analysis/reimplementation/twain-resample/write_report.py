from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def read(p):return json.loads((HERE/p).read_text())
def main():
 ref=read('original-reference-results.json');pi=read('pi-native/result.json');receipt=read('pi-native/ssh-result.json');cpu=read('windows-CPU-results.json');delivery=read('source-rebuild-result.json');src=read('original-source.json');assert receipt['ssh_wait']==0
 pe_rows='\n'.join('| '+r['arch']+' | '+str(r['bytes'])+' | '+r['sha256']+' |' for r in cpu['builds']);elf_rows='\n'.join('| '+n+' | '+str(r['bytes'])+' | '+r['sha256']+' |' for n,r in pi['artifacts'].items())
 text=f'''# SDK 样条与 RGB 放大内核增量

已新增独立 C 字节通道内核，复刻原 SDK 的横向样条、纵向系数和 RGB 整图放大运算。**尚未接入物理采集，未开放额外 TWAIN DPI；不是完整 SizeBitmap/SDK、S05/S06 或整个驱动验收。**

本轮起点为上一阶段 512 项源索引。既有 509 项输入保持一致，只更新三份当前状态文档；新增内核头/源码、C/Python 专项和 Windows 构建器共五项，当前源索引 517 项。修改前快照和初始计划保留；采集/协商的计划改动仍需在颜色转换等路径齐备后完成。没有将未做的接线记为成功。

## 原始处理路径与本轮接口

原 M1130 数据源 `1001fad0` 对设备 DPI 取 `min(请求 X,1200)`；图像编辑 `10007720→10007480` 按原始观测像素和请求比例调用 LBitmap.Size(...,4)。核对 `ltkrn15u!L_SizeBitmap(1003ee00)`：放大分派到 `L_BicubicResampleBitmap`/`L_BicubicResampleBitmapInt(10036590)`；缩小另走 resample 分支。本轮没有用改 DPI 标签或猜测设备行列替代插值。

新增 `twain_resample.h/.c` 提供四个**独立 C API**：workspace 预算、行运算、纵向运算、packed top-down 整图放大。它们无分配、无 I/O、无全局可变状态，不改输入或借用其所有权。输出/工作区/描述符及源存储不得重叠，纵向只读边界行可别名。完整长度/计数/预算与对齐检查先于输出写入。非空指针仍须指向调用者有效存储，不提供任意地址探测或 SEH。

- 保留 rhs=0 时清零递推槽的分支。
- 保留原 flat 回代顺序：从 width−3 的**首通道**倒退 `(width−4)×channels` 个槽；它与教科书逐通道自然样条不同，会造成输出差异。
- 横向和纵向分别保留 binary32 中间存储、首行/列重复、端点延拓、原纵向常数及加 .5 后截断/饱和。
- 支持 1/3 字节通道的算术，**1 通道接口不代表原 Gray8 流程已完成**。原 Gray/BW 还经过 RGB 转换/调色板，BW 另有抖动；当前通道回代异常使这些步骤不能省略。
- 缩小进入原另一算法；本接口明确拒绝，未用放大核近似它。
- 有限正值整数部分通过 binary64 位域提取，避免 MSVC `_ftol` 依赖。x86 DLL 使用 x87、没有 SSE/SSE2；x64 使用其标准指令集。当前证据只针对 x87 CW027f/default MXCSR 等已记录模式。

## 原代码对照

原材料 `{src['path']}`，{src['bytes']:,} 字节，SHA-256 `{src['sha256']}`。`original-selected.c/.asm` 保留 SDK 原始路径；相关 M1130 来源仍是上一阶段已固定的数据源。

Unicorn 解释执行登记函数，单调用指令/时间有界、越出范围停止；原横向递推/回代、插值、纵向系数、字节截断和完整 RGB 数学循环实际执行。内存分配/释放、bitmap 锁/行存取、状态回调和最终 bookkeeping 被固定 fixture 替代。RGB24→RGB24 同顺序转换仅断言为 identity，未执行转换器，也没有借此证明 Gray/BW。没有 Windows PE OS 加载或 DLL 初始化。

| 对照内容 | 当前结果 |
|---|---:|
| 行/系数调用（1/3 通道，width 1…33，多种倍数） | **394** |
| 行输出字节 | 60,712 |
| binary32 系数值逐项比对 | 13,460 |
| 纵向调用/输出字节 | **1,008** / 10,248 |
| RGB 整图/像素 | **60** / 39,123 |
| RGB 逻辑像素字节 | 117,369 |

行及系数文件 `original-row-vectors.bin` 共 114,552 字节，SHA-256 `{ref['row_vector_sha256']}`。RGB 文件 `original-RGB-vectors.bin` 的 SHA-256 为 `{ref['RGB_vector_sha256']}`。比较逻辑像素；不把原分配器留下的行填充当作图像内容或确定行为。fixture 行填充使用哨兵。首次完整图像模拟达到原先十万指令上限，未当成算法结果；扩大为有界千万指令/十秒后完成，诊断保留。

这里只完成字节插值/RGB 运算；原 SizeBitmap 的全部验证、许可、分配器、状态/取消回调、位图所有权、其他位深及原 C++/导出 ABI 均未完成。

## 本机、Pi 与两架构代码

本机最终 **3 项方法**通过：优化、ASan/UBSan 和 **24 份**合成 scalar/RGB DIB→BMP 的 Pillow 独立解码，涵盖 2/4/16 倍、源行填充与输入保持。C 专项十组，含已固定原像素/系数、常量图像、预算、NaN fraction、重叠及描述符保护。scalar 图像只检验原始单通道内核和容器，不声称等同原 Gray pipeline。

当前 Pi uid1000/ARMv6/32 位，目录 `{pi['directory']}`。一次主 SSH 的五条子命令全部 wait0/stderr0，SSH wait0/stderr0，{receipt['seconds']:.3f} 秒：O0/O2 构建与执行、共享库构建。`.so` 由 ctypes **实际加载**，重放 394 行/系数和 60 份 RGB 图像；两份向量已从 SSH 取回，与原对照文件逐字节一致。旧 SSE/浮点转换版本另保留在 `before-x87/`，不替代当前源码的 Pi 结果。

| 当前 Pi ELF | 字节 | SHA-256 |
|---|---:|---|
{elf_rows}

新两份数值 DLL 不含导入和入口初始化，导出上述四个独立 C 名称；**未在 Windows 执行**。它们的纯数学机器码在 x86/x64 CPU 模拟中各重放 60 图，结果都等于原 RGB 向量，验证了当前 C 布局及参数传递的数学路径。x86 1731 条已解码指令无 SSE 操作数；x64 7 条 unwind。该检查不能证明 Windows 模块加载、系统回调、旧 CPU/FPU 全模式或驱动集成。

| 数值 DLL | 字节 | SHA-256 |
|---|---:|---|
{pe_rows}

初始 x86 cdecl 导出被重复加下划线而链接失败，已改为直接 C 导出；原诊断在 `windows-initial/`。存储尺寸静态断言后的源重建与已模拟 DLL 字节相同，编译源哈希已重新核对。没有凭源相似就沿用旧产物。

## 源码交付与未完成项

源码包：[m1136-cubic-kernel-source.zip](delivery/m1136-cubic-kernel-source.zip)，**64 文件、{delivery['archive']['bytes']:,} 字节**，SHA-256 **`{delivery['archive']['sha256']}`**。GPL-2.0-or-later；不包含原 SDK DLL、生成 PE/ELF、凭据或真实图像。从包内源码逐字节重建两份新数值 DLL 和六份既有 TWAIN PE；后六份保持前阶段字节值。**31 项隔离方法**通过，当前构建依赖/限制见 BUILD.md。

这是一项必要的 SDK/图像链路组件。原 Gray/BW 转换、palette/抖动、缩小、其他位深、11 档 DPI 的输出尺寸/预算与不可变请求/采集接线、不等 X/Y、全部图像编辑/预览及原 ABI 继续开放。当前采集前端和 DPI 列表保持既有源版本，不能将独立内核可算 16 倍写成驱动已经支持 19200 DPI。

本轮没有 START、真实 USB、物理图像、服务修改、用户文档访问或虚拟机操作。真实独立扫描、Windows 加载/安装/spooler/WIA/内核、完整 SDK/UI/本地化/旧平台/安装升级回滚与整个驱动仍需完成，目标保持 active。
'''
 (HERE/'REPORT.md').write_text(text);print('Wrote completed cubic kernel component report')
if __name__=='__main__':main()
