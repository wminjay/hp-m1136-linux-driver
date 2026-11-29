# Windows GDI 与 Spooler 逐份整理验收探针

基线为 `ff026d7`。探针通过 Winspool 查询独立队列和 `DC_COLLATE`。用 `DocumentPropertiesW` 合并 A4 纵向、两份和逐份整理请求，经 `CreateDCW` 与 `StartDocW` 提交三张不同标记的页面。探针只使用 `M1136 GDI Validation` 独立队列和专用本地文件端口，并记录绘图尺寸和 GDI 作业 ID。[CreateDCW](https://learn.microsoft.com/windows/win32/api/wingdi/nf-wingdi-createdcw) [StartDocW](https://learn.microsoft.com/windows/win32/api/wingdi/nf-wingdi-startdocw) [PatBlt](https://learn.microsoft.com/windows/win32/api/wingdi/nf-wingdi-patblt)

主机核验器要求捕获为单一完整的 PJL/ZJS 作业。校验 A4、600 dpi、每页设备份数为 1、页序 1、2、3、1、2、3 以及两套页面记录的字节一致性。独立 JBIG 解码器读取第一套页面，逐像素核对黑色标记、白底和填充位。[JBIG 解码器构建](../print-jbig-abi/BUILD.md)

## 已验证

- x86 和 x64 分别使用实际 Windows SDK 头文件编译，两次构建各自一致。两版只导入 Kernel32、Gdi32 与 Winspool 的 23 个接口，各自的五项 Winspool 导入均在目标 LTSC 安装映像中核对。
- 核验器通过生产 `pj_stage_*` 编码的 4800×6827 六页合成作业。输出 2483 字节，SHA-256 为 `be44bb34e385d3ab0efe07640d2a26d388a993e8f6489c9f29d25420bb6fe69d`。83×104 非整 DWORD 页宽样本也通过。8 个反例覆盖截断、重复文档、无提交记录、无效作业 ID、页序错误、第二套页面不一致和设备份数错误。
- 新 ISO 位于 `toolchain/windows-driver-lab/print-spooler-gdi.tz9uR9/m1136-gdi-validation.iso`。两版探针、当前驱动候选和既有服务探测工具共 12 项，已解包逐字节核对。ISO SHA-256 为 `98b6e0823d545e2b9004044eb700195a7047eb5b373eece1c6d8b1546dbf973d`。

## 完整来宾验收

先验证 Spooler 可用，并为当前候选生成来宾信任的测试签名 CAT。用 `pnputil /add-driver` 将签名后的 `m1136print.inf` 加入来宾驱动存储，再用 `Add-PrinterDriver -Name 'M1136 Independent Print'` 注册驱动。以管理员 PowerShell 创建专用文件端口和本地队列。[测试签名](https://learn.microsoft.com/windows-hardware/drivers/install/test-signing) [Add-PrinterDriver](https://learn.microsoft.com/powershell/module/printmanagement/add-printerdriver) [Add-PrinterPort](https://learn.microsoft.com/powershell/module/printmanagement/add-printerport) [Add-Printer](https://learn.microsoft.com/powershell/module/printmanagement/add-printer)

```powershell
$ErrorActionPreference = 'Stop'
$queue = 'M1136 GDI Validation'
$port = 'C:\M1136-GDI-Lab\collated.zjs'
New-Item -Path (Split-Path $port) -ItemType Directory
Add-PrinterPort -Name $port
Add-Printer -Name $queue -DriverName 'M1136 Independent Print' -PortName $port `
    -PrintProcessor M1136Imf -Datatype IMF -KeepPrintedJobs
```

在 `cmd.exe` 运行 ISO 对应架构的探针，用 `>` 将 ASCII 标准输出保存为 `C:\M1136-GDI-Lab\gdi.log`。记录进程退出值和同一作业 ID 的 Spooler 最终状态。作业完成后取回 `collated.zjs` 和 `gdi.log`，在项目根目录核验。随后删除本次创建的队列和端口，并验证驱动移除与回滚。

```sh
python3 -m tools.verify_print_spooler_gdi collated.zjs gdi.log --decoder /path/to/public-decoder
```

用 `python3 -m tools.build_print_spooler_gdi_win32` 重建探针。`--sdk-include` 指向含 `um`、`shared`、`ucrt` 的 SDK 版本目录，`--crt-include` 指向提供 `excpt.h` 的 CRT 头文件目录。本次使用 SDK 10.0.26100.3916 和 WDK 10.0.26100.6584 的 CRT 头文件。原生探针执行、CAT 签名、实际队列捕获和物理设备验收均待完成。[外置来宾状态](../windows-lab-external/REPORT.md)
