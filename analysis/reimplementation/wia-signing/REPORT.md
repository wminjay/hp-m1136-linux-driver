# Windows WIA 候选目录签名介质

基线为 `512fbf2`。从与当前源码一致的 x86/x64 构建收据重组扫描候选，验证两份 PE、独立 WIA COM 类标识和 INF 中的 USB MI_02 安装接线。候选 ZIP 为 80083 字节，SHA-256 为 `c3ced319c5f85348438aa2340a7f3e883fe631787c204b2cef75ca21ef7b511b`。[扫描候选](../../../toolchain/windows-driver-lab/wia-signing.SMlqX0/package/m1136-wia-scanner-unsigned.zip)

沿用打印签名工具，加入对 WIA 包清单的识别。新的签名目录含 `m1136wia.inf` 和两份本机架构 DLL。脚本配置 Inf2Cat 为 Windows 10 21H2 x86/x64 生成 `m1136wia.cat`，用指定证书签名，并通过 SignTool 验证目录和每个成员。脚本在这些检查和三项驱动文件摘要复核成功后写成功收据。ISO 同时载有微软 WDK 的 InfVerif 和 Inf2Cat，以及微软 SDK 的 SignTool。[Inf2Cat 目标版本](https://learn.microsoft.com/windows-hardware/drivers/devtest/inf2cat) [微软 PnP 目录说明](https://learn.microsoft.com/windows-hardware/drivers/install/creating-a-catalog-file-for-a-pnp-driver-package)

用 7-Zip 读回 WIA ISO，27 个文件内容与输入一致。ISO 为 7221248 字节，SHA-256 为 `edfb32321b391634221d85c0a5b5fecaf9f942e247a8874523b476ee51c1f588`。原打印入口也用原输入重建，33 个文件通过读回校验。[WIA 验收 ISO](../../../toolchain/windows-driver-lab/wia-signing.SMlqX0/guest/m1136-wia-signing.iso)

主机的 PowerShell 7.4.22 使用替身签名工具，通过 WIA 三成员及打印八成员工作流。WIA 四项失败验证分别检查了 x64 文件篡改、CAT 缺失、目录成员拒绝、签名后文件变更，均没有生成成功收据。六项 WIA 安装元数据测试通过。介质构建器也在创建输出前拒绝了摘要不匹配的 x64 DLL。[脚本验证记录](../../../toolchain/windows-driver-lab/wia-signing.SMlqX0/runner-results.txt)

完整 Windows 来宾安装完成后，使用已有的实验室证书流程，在 WIA 介质上运行 `tools\infverif\infverif.exe /h /v <介质盘符>:\driver\m1136wia.inf`，再运行 `sign_catalog.ps1` 指定新的输出目录及证书指纹。来宾内目录生成和签名验证、PnP 对签名的接受、MI_02 驱动绑定、WIA 服务采集及回滚均仍待执行。Mac 主机的替身运行未调用微软签名工具。[实验室证书流程](../print-signing/REPORT.md) [扫描器安装验收](../../../driver_reimplementation/WINDOWS-SCANNER.md)
