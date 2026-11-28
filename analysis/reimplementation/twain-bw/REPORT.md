# TWAIN 默认黑白模式、位深与三种传输

当前共享核心及绑定前端已能把 Gray6 采集结果转换成 BW1，并通过 NATIVE、MEMORY、
FILE 三条路径传输。下列验证通过；**只有默认亮度已接，整个驱动仍未完成，S03/S05/S06
不关闭**。未新增物理扫描、打印、服务修改或 Windows/VM 操作。

## 原始契约及独立实现

原始材料摘要、地址及片段见[来源清单](original-sources.json)与各 `*-selected.asm`。
包括 M1130.ds、Ltwvc15u.dll 和 Ltimgutl15u.dll，未修改或发行这些二进制。
本项目参考反编译及指令，不能标作 clean-room。

- `ScanToLeadBitmap 0x1001fad0` 对 BW/Gray 使用 Gray6，彩色使用其他格式；本轮
  保持 Gray6 路径。采集预算仍按完整 Gray8 中间图计算，不能靠位压缩绕过原有预算。
- `0x100078d8..0x1000790d` 先把亮度 -1000..1000 映射到 0..255，非负 half-up；
  默认 0 对应 128，传给 ConvertToBw 的 low 为 **255−128=127**。
  LBitmap 的虚表 `0x100ac224+0x2a0` 指向 IntensityDetect，不是自动阈值算法。
  [SDK 15 官方接口](https://www.leadtools.com/help/leadtools/v15/main/api/dllref/l_intensitydetectbitmap.htm)
  说明内外强度区间和 master 通道；实际取得的 palette 叶函数进一步确认边界包含 low。
- `0x10008330` 的 Gray8 identity palette 分支把 `value>=low` 映射成白色，其他为黑色。
  本方实现使用 MSB-first、0 黑/1 白，行对齐到四字节，与原 BW 内存路径的 stride 公式
  相符。额外 tail bits/padding 确定性清零；不声称复刻原库未定义的填充字节。
- 原 bit-depth 与 pixel-type 不是同一个状态：SET depth 1 写 slot 并强制 BW；SET 8
  写 slot、保留 pixel-type；SET 24 仅强制 RGB、**不写 slot**。选择 pixel-type 会写其
  正常 bit-depth。现有 ImageInfo 按实际快照格式返回，保留这类协商不一致。

[`tw_bw_pack_gray`](../../../driver_reimplementation/native/twain_dib.c)提供 0..255 阈值的
无分配转换，先校验尺寸/容量/重叠，再写输出。支持精确原地转换；若对齐使很窄的行
变长，则从后往前处理行，否则从前往后，防止覆盖未读像素。拒绝其他局部重叠。
只在 producing adapter 发布不可变页面之前转换，不修改已交给应用的快照。

[`scanner_capture_win32.c`](../../../driver_reimplementation/native/scanner_capture_win32.c)
仍执行原 GET/LOCK/SET/START/图像/RELEASE 链路；设备完成和句柄关闭后，在自身
pixel buffer 内转换，再发布 BW 页面。原 Gray/RGB 采集及三个缓冲的释放/隔离策略保留。

共享核心接受 BW 页面，报告单通道/1 bit ImageInfo。MEMORY 返回带四字节对齐的
顶向下位流；NATIVE 返回黑/白二色表、底向上的 1-bit DIB；FILE 按现有原始保存路径
展开为 24-bit BMP，而不是擅自改成 1-bit 文件格式。逻辑关闭再打开会恢复默认像素与位深。
实际 DS 默认仍为 RGB150/NATIVE0；能力数量不变，pixel enum 新增 BW0，bit-depth enum
公布 1/8/24。原协议全部容器、默认/RESET/无效组合仍未齐全。

## 实际验证与边界

- [本机最终记录](host-final.json)：**20 项方法**通过，含优化及 ASan/UBSan。
  新 C fixture 10 组，涵盖压缩/窄行原地扩展、所有 65,536 个阈值/像素判断、错误前
  不写输出、DIB/BMP、位深联动、Gray8 预算、分配重试/应用句柄所有权及释放失败隔离。
- 新的独立 Pillow 检查含 **132 个输入组合、264 份 DIB/BMP 解码**，验证尺寸、位序、
  方向、阈值端点、非整字节宽度、零填充和像素值；不拿同一编码函数的输出自比作解码。
  既有 Gray/RGB 解码及单位/布局、核心/文件等回归同时通过。
- [受限原代码对照](original-reference-results.json)：256 个阈值×256 个 Gray8 值，
  **65,536 个判断一致**。只在 Unicorn 2.1.4 执行指定 palette 叶函数，模拟两项已知
  Get/PutBitmapColors 调用的 identity palette，512 次拦截均检查参数和返回位置。
  没有 Windows loader、完整 SDK/文件转换或物理设备执行，不据此关闭 SDK/Windows 验收。
- [当前 Pi 结果](pi-native/result.json)：普通 uid 1000、ARMv6/32 位，**22 条命令 wait 0**。
  BW C fixture O0/O2 分别 10 组，实际绑定 DS/传输/ASP 代码在 fake Win32/USB 接口上
  运行 17 个场景，含新增 MEMORY/NATIVE/FILE BW、既有 Gray/RGB、短写/缺行/超时/
  多设备/无效窗口/预算拒绝。故障场景以预期失败/隔离为通过，不是设备错误恢复验收。
  [SSH receipt](pi-native/ssh-result.json) wait 0、114.365 秒、stderr 0 字节；三 ELF 已取回。
  无 sudo、真实 USB、服务、用户文档或 Windows 动作。
- [Windows 构建](windows-results.json)与[结构检查](pe-audits.json)：四个 DS 和两个
  客户端 x86/x64 编译通过，DS_Entry ordinal 1；x64 capture/unbound/client 展开记录
  分别为 44/17/3。客户端只用于未绑定 DS，本轮没有运行、注册或安装 PE。
- [纯源码独立重建](source-rebuild-result.json)：53 文件包提取后 20 项方法通过，
  六个 PE 与本轮产物逐字节一致。源码包无原始或已编译 DLL/DS/EXE/SYS/库。

| 产物 | x86 字节 | x64 字节 |
|---|---:|---:|
| 未绑定 DS | 18432 | 19456 |
| 诊断客户端 | 5120 | 5632 |
| 绑定采集 DS | 36352 | 38912 |

## 初始问题及后续范围

首次本机检查中，C/绑定模型通过，但开发 venv 缺 Pillow，三个解码模块报导入错误。
[初始错误](host-initial.stderr)保留；随后只在本项目 venv 安装 Pillow 12.0.0，并重新完成
最终和源码包测试。没有跳过解码测试，也不把初次失败记成通过。

**完整亮度尚未接入**：纯转换器支持阈值参数，而 DS 当前只使用原默认 127；未公布
虚假的可调亮度能力。palette、完整图像编辑/缩放/插值、UI/DSM、异步取消/多设备/恢复、
真实 Windows 与独立扫描图像、完整 WIA/打印/SDK/旧系统/安装等仍开放。

研究还发现[上一单位阶段的剩余差异](followup-findings.json)：原 units 枚举是 INT16，
ONEVALUE 实际是 UINT16；GETDEFAULT 经过的当前值行为也需完整分派核对。上一阶段的
换算数值通过不能证明这些容器/默认行为，本轮没有悄悄改写其历史证据，矩阵已注明仍缺。

[源码 ZIP](delivery/m1136-twain-bw-source.zip)为 **89470 字节**，SHA256
`b65b9d11efe0154571a6f88073243f271b07af965198c372e1a3c47a7285f86f`。
对应源码为 GPL-2.0-or-later 并附 COPYING，[BUILD.md](BUILD.md)列出 Pillow/编译器依赖、
交叉编译方法及未绑定/物理采集变体的区别。该包是完整目标的功能增量，不能作为整套驱动交付。
