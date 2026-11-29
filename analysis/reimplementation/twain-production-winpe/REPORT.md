# WinPE x64 TWAIN 绑定数据源验收

基线为 `0efb95f`。探针通过 Windows 的 `LoadLibraryExW` 在探针目录和系统目录中查找 `TWAINDSM.dll`。隔离环境可将可信的官方 DSM 放在探针旁，常规 Windows 安装也可使用系统目录中的 DSM。[双架构验收包](../twain-dsm-package/REPORT.md)

在 Windows 10 LTSC 2021 x64 安装介质的 WinPE 控制台执行 `D:\go.cmd`。虚拟机没有连接打印机 USB。脚本从已读回核验的 ISO 将 x64 官方 DSM 和探针复制到 `X:\m1136-production-dsm`，将绑定 USBSCAN 的数据源暂存到 `X:\Windows\twain_64\m1136-production-dsm`。探针由 DSM 枚举并打开唯一匹配的数据源，读取 `CAP_XFERCOUNT` 当前值，再关闭数据源及 DSM。脚本把数据源移出发现路径并移除空子目录。以下为控制台目视抄录。

```text
Microsoft Windows [Version 10.0.19041.1288]
DSM_EXIT=0
RETIRE_EXIT=0
EMPTY_DIR_EXIT=0
PASS Independent M1136 capture, CAP_XFERCOUNT=-1, source and DSM closed
```

介质中的官方 `TWAINDSM.dll` 为 2.5.1 x64。测试后关闭了验收控制台并换回原 Windows 安装镜像。该测试覆盖已绑定数据源的发现、身份匹配、启动和能力查询。x86 原生执行、已安装 Windows 上的注册与卸载、USBSCAN 和图像传输仍待验收。采集路径测试另有合成传输的原生记录。[TWAIN DSM 2.5.1](https://github.com/twain/twain-dsm/releases/tag/v2.5.1) · [合成传输验收](../windows-real-dsm/REPORT.md)

验收包重新构建了 x86 和 x64 探针，主机模型通过唯一匹配、缺失匹配、重复匹配和能力值错误四项，并检查相应的关闭及容器释放。ISO 五个文件提取后与写入源逐字节一致。

| 本地验收输入 | SHA-256 |
| --- | --- |
| x64 `TWAINDSM.dll` | `25869f88a2bc76ded62a13aaea9f2084f0165bfdbbb7f46b9c3a43298938d467` |
| x64 `m1136-twain-dsm-probe.exe` | `3ea9808ec714d6c46c9264d4d6a3daa5f654d73374443b2ba6503c5278af7ebb` |
| x64 `m1136_twain_capture_partial.ds` | `895413d470a0803385c8a5c58e3c81d13776543942b5774c51221f264c613e8d` |
| `go.cmd` | `2ced245575898d05ab4fb21a40171e50376f61e5b8e2511bce9a6374976c1b14` |
| `m1136-production-dsm.iso` | `2fa64d9287b0de72d8bc75aed01ea0e94de7c62d7710d2132a77183af50724aa` |
| `m1136-twain-dsm-lab.zip` | `57f5fd0e574889147ac20d5b0c9fb9ab4d534a52a82e06c389e0a8f6efc71378` |

## 新版 x64 探针的单页验收

基线为 `8cf0e69`。新建无硬盘的 x86-64 WinPE 测试机，使用两个只读光驱，关闭网络、主机 USB、剪贴板和目录共享。原 Windows 10 LTSC 2021 x64 评估镜像副本的 SHA-256 与已核验版本一致。验收 ISO 的 8 个文件解包后与源目录逐字节一致，其中 5 个 PE 均确认为 AMD64。x64 探针取自与 x86 单页验收同一版的通用介质。[x86 单页验收](../windows-x86-driver-lab/REPORT.md) · [x64 介质摘要](../../../toolchain/windows-driver-lab/windows-twain-stream-x64.7P49Gs/hashes.txt) · [PE 审计](../../../toolchain/windows-driver-lab/windows-twain-stream-x64.7P49Gs/pe-audit.json)

在 `E:\go.cmd` 中先用官方 DSM 2.5.1 枚举绑定 USBSCAN 的发布候选源，读取 `CAP_XFERCOUNT=-1`，关闭数据源和 DSM。然后指向 RAM 盘已存在的输出文件，探针按预期拒绝。将候选源移出发现目录后，再暂存只提供单页合成输入的测试源。实际 TWAIN 前端、流式解码和原生 DIB 传输生成 300 × 300、150 dpi 的 24 位 BMP。独立 x64 比较程序确认全部 270,054 字节与预生成参考相同。

以下为控制台目视抄录。

```text
PASS Independent M1136 capture, CAP_XFERCOUNT=-1, source and DSM closed
BOUND_ENUM_EXIT=0
FAIL capture output path is not new
EXISTING_PATH_EXIT=1
Microsoft Windows [Version 10.0.19041.1288]
ARCH=AMD64
SYNTHETIC_SCAN_SOURCE=1
PASS Independent M1136 native BMP transfer, source and DSM closed
PROBE_EXIT=0
EXACT_BMP_COMPARE_EXIT=0
RETIRE_EXIT=0
EMPTY_DIR_EXIT=0
```

另有 16 项主机 TWAIN 及 Windows 证据回归通过。用 `wpeutil shutdown` 关闭测试机，核对 UTM 启动前和关机后的虚拟机状态一致。两种架构的单页探针已通过 WinPE 合成图像验收。完整系统上的驱动签名、安装、应用绑定和真实 USB 扫描仍待验证。[x64 关机状态](../../../toolchain/windows-driver-lab/windows-twain-stream-x64.7P49Gs/vm-after.txt)
