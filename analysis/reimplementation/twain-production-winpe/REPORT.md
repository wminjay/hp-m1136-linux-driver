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
