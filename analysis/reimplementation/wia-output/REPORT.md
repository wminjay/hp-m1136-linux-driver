# WIA 输出旋转与 RAW 传输增量

2026-11-26。**完整驱动未完成，S07 继续开放。** 在[上一阶段的平板采集链路](../wia-acquire/REPORT.md)上扩展 BMP/RAW 输出和逆时针 0/90/180/270 度旋转。两架构模块已构建；本机优化和 ASan/UBSan 检查通过。Pi 同源合成验证亦通过。没有执行 Windows PE 或进行真实图像扫描。

本轮产品修改集中在 [wia_acquire.c](../../../driver_reimplementation/native/wia_acquire.c)。COM 路由、系统适配、属性表、格式枚举、设备树和底层采集/USB 引擎沿用上一阶段；[现有输入差异](existing-source-changes.diff)与[源码摘要](current-source-pins.json)记录最终修改范围。

## 输出行为与依据

旋转在采集并裁取物理选择区域后进行，不改变设备矩形；90/270 度交换输出宽高，BMP/RAW 头及 transfer context 同步更新。方向遵循微软 [WIA_IPS_ROTATION 契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-ips-rotation)。原始 DLL 有旋转属性初始化，但本轮未证明原始采集代码实际按相同方式处理旋转；新增行为不能当作原厂运行等价证明。

BMP 延续 1/8/24 位、底朝上、四字节对齐、黑白/灰度 palette 和 BGR 彩色输出。RAW 使用 80 字节 WRAW 头，版本 0x10000、顶朝下的对齐 packed 行、无压缩或 palette，黑白/灰度为 WHITE_1。传输上下文接受 RAW datatype 2（Gray8，传入 depth1 时阈值化为黑白）、6（RGB24）、7（BGR24）。RAW datatype 0/3 不被默认为灰度/彩色；BMP 仍用原有 0/2/3。阈值比较规则保留上一阶段的 >=；未证明原 SDK 在临界值及全部图像曲线上的行为。

RAW 头字段、行对齐和 palette 省略依据微软 [RAW 头](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-raw-data-header)、[RAW 传输](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/raw-format-data-transfer)及 [DATATYPE](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/wia-ipa-datatype)；WHITE_1、RAW_RGB/BGR 常量核对 [Microsoft 头文件](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/WiaDef.h)。这些是接口事实和新实现，没有复制微软实现或头文件参与编译。

原始静态依据见 [original-contract.json](original-contract.json)和[提取脚本](extract_original.py)：两份原 DLL 摘要、八个函数区间、九处既有指令和两处 WRAW 标记。[x86 RAW helper](x86-5a10-raw-header.asm)和[x64 RAW helper](x64-69f0-raw-header.asm)都写入 0x50 字节头、0x10000 版本、数据偏移 0x50 与 LineOrder1。原 helper 对 0x100a（FORMAT GUID）作标量读取并放入 DataType 字段，存在疑点；新代码使用已验证的 datatype，不复制该可疑读取。原始流采集、尺寸/状态时序、原 allocator 与补头路径仍有明确差异，没有运行原始 DLL。

**RAW 目前是底层传输上下文能力。原始 BMP-only 格式枚举和属性 valid list 保持不变；RAW6/7 也未加入默认 datatype 列表。** 因而不能宣称普通 Windows 应用能选择 RAW，或 WIA 服务已接受该配置。更正：现有属性校验器实际上保留原包的 `RAW` 扩展名，并非空字符串；它与微软 RAW 传输要求空扩展名的契约存在差异。完整格式公布、属性联动和服务运行仍属于 S07 待完成项。

## 边界与清理

行缓冲位于现有堆工作区，容量从 16,384 调整到 30,000 字节，可容纳最多 10,000 源行旋转后的 RGB 行。保留原采集容量及覆盖检查，裁剪不足直接失败，不插值或补白。新增拒绝 rotation 范围外和非零压缩；检查在实际采集前完成。

仍按一次 header、逐行写入应用流，零初始化 padding 和黑白尾位，不 seek/truncate 或重试短写。取消、回调失败、已知 COM/BSTR 清理、未知 I/O 保留设备借用与阻断沿用前一阶段。新缓冲区未改变分配次数或公共 ABI；完整并发/服务生命周期仍未证明。

## 验证与交付

本机 [最终检查](validation-20261126-174644/result.json)为六项 Python 检查通过，12.44 秒：COM、实际 WQ→CP→SW→AC stream 链路、既有 capture-port suite 各有优化和 ASan/UBSan 构建。共享 [系统 API fixture](../../../test_scanner_capture_port.c)新增可变合成图像尺寸，既有 capture-port 检查因此一并回归。

[88 场景 fixture](../../../test_wia_acquire.c)包含 39 个成功输出和 49 个错误/取消/清理场景。[独立 Python 解码](../../../test_wia_acquire.py)实际检查 20 份 BMP 和 19 份 RAW 的头、尺寸、位深、DPI、色序、行方向、palette、padding、黑白尾位及全部像素。期望图像通过源矩阵裁取后转置/反转生成，不复用 C 的逐像素逆映射。包括所有格式/位深的四向旋转、横纵裁剪后旋转、9 像素黑白跨字节和 1×6000 RGB 旋转为 6000×1（18,000 字节行）。这两个大行场景也经过实际 CP/SW/AC 核心，只有系统 API 为替身。

既有 COM/硬件/初始化/树/能力/格式/属性组、33 路由、4,000 次引用循环及 180 次属性辅助请求继续通过。COM 正向路径仍用 capture callback 替身；独立 stream fixture 则运行真实采集核心。所有图像为生成数据。

[Pi 最终输出](pi-validation/20261126-174123-9db0d7/ssh.stdout)记录同源 ARMv6/32 位构建及 COM suite、88 个 stream 场景、20 BMP/19 RAW 独立解码全部通过；[SSH 收据](pi-validation/20261126-174123-9db0d7/ssh-result.json)为 wait0、221.78 秒，91 条编译/运行命令均 wait0。以 uid1000 运行，无 root、真实 USB、服务修改、安装或图像采集。

[x86 静态检查](windows-x86-current/static-verification.json)、[x64 静态检查](windows-x64-current/static-verification.json)、[两架构各 55 项布局断言](abi-layout-probe-final/result.json)通过。原五项导出、八个系统 DLL 的导入集合、资源表保持；无 CRT/厂商 DLL、TLS、延迟导入或可写可执行节。没有执行 PE。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| x86 / m1136_wia2_com_partial.dll | 62,464 | `6e413252d3bd455cc8e0e7a3e03d7635f20e488e66e8a6bf1b7320d5bce0b157` |
| x86 / test-wia-com.exe | 5,120 | `5af5a48d96f0484ecab5a89f79037a64567e30755d9eb5bd43795df9acc8d44b` |
| x64 / m1136_wia2_com_partial.dll | 68,608 | `af7c88a735d18f1cc4bb9387e56d9c7229324a009ab2a15e5624263e45dd3076` |
| x64 / test-wia-com.exe | 5,632 | `2639d1d80cee5c8a81b79f33060b5fac50e78a250beb60d5bc3e40fd8587ff05` |

[m1136-wia-output-partial.zip](m1136-wia-output-partial.zip) 为 221,065 字节，SHA256 `34a33b79430ea510534968fdba2acc521ec61c262de1cee75ee5a01658268c73`，74 文件、55 个 source 文件。包含 GPL-2.0-or-later 对应源码、fixtures、构建工具、GPL 全文和 [BUILD 说明](package/BUILD.md)，不含原厂二进制。

[独立仅源码验证](independent-source-validation/result.json)从 ZIP 的 source 重建四 PE，均与交付二进制逐字节一致，六项检查全部通过。Windows客户端和上一版相同，仅为不带有效设备上下文的 ABI 探针，没有执行或扫描。

[最终核验](final-check.json)检查本机/Pi 当前源码、历史输入、原始指令/数据、资源、ABI、包内四 PE 重建及报告链接。原始证据和前一阶段交付保留。首次仅源码检查发现遗漏两个传输测试依赖；[首包和失败记录](packaging-attempt-1/README.md)已保留，补齐源码依赖后另行封装和验证，未改产品或 Pi 源码。

Windows 实际服务/端口/应用及安装回滚、真实独立扫描、其余采集模式、亮度/对比度与完整 SDK 图像处理、TWAIN/WIA1、UI/SDK/安装器和完整平台范围仍开放。真实图像仍待非敏感或空白原稿状态明确；本轮合成结果不代替实扫或完整驱动验收。
