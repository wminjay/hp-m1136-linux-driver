# Windows x86 TWAIN 原生验证与系统依赖核对

基线为 `580ac11`。取得微软的 Windows 10 Enterprise LTSC 2021 x86 英文评估 ISO，3,452,129,280 字节，SHA-256 与微软发布的值相符。新建无硬盘的独立 UTM 来宾，使用 i386、2 GiB 内存和两个只读光驱，关闭网络、主机目录、剪贴板和物理 USB 转发。Windows 安装镜像与放入虚拟机包的副本经逐字节比对。[微软评估镜像 SHA-256](https://download.microsoft.com/download/c/1/1/c11d2ca5-967c-45c0-bc7d-2d9ca3f1fe07/Windows10Enterprise22H2HashValues.pdf)

从现有 TWAIN 验收 ZIP 暂存 x86 探针和绑定 USBSCAN 的数据源，逐项核对 ZIP 清单。验收 ISO 同时带官方 DSM 2.5.1 x86 及许可，五份文件读回一致。WinPE 启动后在控制台运行 `E:\go.cmd`。脚本确认 RAM 盘与原生 x86 环境，在 `X:\Windows\twain_32\m1136-x86-twain` 暂存数据源。探针通过官方 DSM 枚举唯一匹配项，打开并读取 `CAP_XFERCOUNT` 后关闭。验收脚本退役数据源并移除空子目录。以下为控制台目视抄录。[官方 TWAIN DSM 2.5.1](https://github.com/twain/twain-dsm/releases/tag/v2.5.1) · [此前独立 x64 验收](../twain-production-winpe/REPORT.md)

```text
Microsoft Windows [Version 10.0.19041.1288]
ARCH=x86
PASS Independent M1136 capture, CAP_XFERCOUNT=-1, source and DSM closed
DSM_EXIT=0
RETIRE_EXIT=0
EMPTY_DIR_EXIT=0
```

通过 `wpeutil shutdown` 关机，UTM 确认 stopped。没有进入系统安装流程，也没有触发设备采集。Mac 上通过 13 项 TWAIN 和 WIA 包装回归。

分别对照原生 x86 WIM 的两个索引。完整安装映像对 WIA 的 57 条直接导入和三个打印 DLL 的 57 条直接导入都提供对应导出。启动映像缺少 `wiaservc.dll` 和 `spoolss.dll`。26 份安装文件和 20 份启动文件的提取结果均与 WIM 记录的 SHA-1 相符。该检查提供安装基线，完整系统内的驱动注册、签名、服务加载、卸载和设备操作仍待验收。[依赖检查结果](../../../toolchain/windows-driver-lab/windows-x86-lab.Pn8ZSw/x86-install-import-results.json)

| 验收输入 | SHA-256 |
| --- | --- |
| Windows 官方 x86 ISO | `aa72ffc89fa544f2f6f6771c85478eeb7b59bfe6cbdeaa05493042d4a0a856d6` |
| x86 TWAIN 验收 ISO | `43d084b186738d3971613ab540520a89e08ce0f280a6a969649a9999be4695c5` |
| x86 `TWAINDSM.dll` | `cee9a6ff8026dde09eda9f892c57cc928d42e4a4d22bb740fe38ee6e91797a28` |
| x86 `m1136-twain-dsm-probe.exe` | `3f5c78500cb595c2eb73d094e444daddda9065fe223f97707f1a21d48a752af3` |
| x86 `m1136_twain_capture_partial.ds` | `3e0b211815edd4f0ca66113345bc83f0b7b4de6018b76c8380e3e21c137da652` |
