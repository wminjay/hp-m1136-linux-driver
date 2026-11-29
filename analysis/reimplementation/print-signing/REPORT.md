# Windows 打印候选的目录签名介质

## WIA 0.2.0.1 未签名目录检查

签名脚本新增 CatalogOnly 入口，可直接运行 Inf2Cat 并保存目录生成日志。成功回执记录 Windows 10 x86/x64 目标、五个暂存驱动成员、原始清单和 CAT 的 SHA-256。实际签名安装使用原有入口和已验证的签名回执。[来宾命令](WINDOWS-LAB.md) · [微软 Inf2Cat](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/inf2cat)

在 x64 WinPE 10.0.19041.1288 中，用当前候选的五个文件实际调用 WDK 10.0.26100.6584 Inf2Cat。来宾缺少 x64 CLR v4 及 mscoree.dll，Inf2Cat 返回 0xC0000135，未产生 CAT。主机从 PE 的 CLR 目录和目标框架元数据核对该程序为 x64 .NET Framework 4.7.2。WinPE 已关闭，原光盘与配置摘要复核通过。[WinPE 控制台抄录](../../../toolchain/windows-driver-lab/wia-catalog.nNki9X/inf2cat-console-transcription.txt) · [PE 核验](../../../toolchain/windows-driver-lab/wia-catalog.nNki9X/inf2cat-pe.txt) · [恢复记录](../../../toolchain/windows-driver-lab/wia-catalog.nNki9X/restored-vm-files.txt)

主机 PowerShell 通过五种合成场景，覆盖产生未签名回执、工具失败、缺少 CAT、空 CAT 和暂存成员被修改。既有签名和绑定模型验证了五项成员检查。新版签名 ISO 和通用验收 ISO 分别读回 30 和 82 个文件。原生目录生成和签名仍待具备运行库的 Windows 环境。[合成目录测试](../../../toolchain/windows-driver-lab/wia-catalog.nNki9X/catalog-final-model.txt) · [签名模型](../../../toolchain/windows-driver-lab/wia-catalog.nNki9X/sign-final-model.txt) · [通用验收 ISO](../../../toolchain/windows-driver-lab/wia-catalog.nNki9X/acceptance-final/m1136-windows-acceptance.iso)

基线为 `bef0726`。新介质将当前打印候选、构建清单、GDI 探针、InfVerif、Inf2Cat 和 SignTool 放在一起。签名脚本在新的可写目录中复制八个驱动文件，按构建清单校验输入及签名后的文件。随后由 Inf2Cat 为 Windows 10 21H2 x86 和 x64 生成 INF 声明的 `m1136print.cat`。SignTool 按指定证书指纹作 SHA-256 签名，先验证目录签名，再单独验证八个成员。成功记录包含目录和源清单的 SHA-256，原生工具的标准输出、错误输出和各阶段失败位置单独保留。[Inf2Cat 目标版本](https://learn.microsoft.com/windows-hardware/drivers/devtest/inf2cat) [SignTool 签名和验证](https://learn.microsoft.com/windows/win32/seccrypto/signtool)

## 已验证

- 官方 WDK 10.0.26100.6584 和 SDK BuildTools 10.0.26100.3916 的 NuGet 包通过既有 SHA-256 核对。两件工具均为 x64 PE。Inf2Cat 的 CLR 元数据声明 .NET Framework 4.7.2，介质包含该工具的四个 HardwareWorkflow 程序集和数据文件。SignTool 目录包含其导入和并行程序集清单使用的相关私有文件。[微软 WDK 下载](https://learn.microsoft.com/windows-hardware/drivers/download-the-wdk)
- 在主机用 PowerShell 7.4.22 和替身工具运行脚本。实际驱动候选通过输入和输出摘要核验，全部八项成员检查和 22 个工具日志均到达。六项失败测试覆盖签名失败、成员校验失败、缺少 CAT、工具改变驱动文件、输出目录已用和输入文件被改动。ISO 构建也拒绝与候选不匹配的清单。[PowerShell 发行包与摘要](https://github.com/PowerShell/PowerShell/releases/tag/v7.4.22)
- 经 7-Zip 解包，ISO 内 33 个文件的 SHA-256 均与源目录一致。介质为 `toolchain/windows-driver-lab/print-signing.1JyBmb/guest/m1136-print-signing.iso`，SHA-256 为 `305eb92c3a472f5e7b4f05c30a6271c03e2341088d2991d96410c6eaddafb1e5`。

## 在隔离 LTSC 来宾执行

在当前用户的 `My` 证书存储准备实验室代码签名证书，完整来宾须信任该证书。隔离来宾可使用下列一次性自签名证书。将 `$media` 指向新验收 ISO 的盘符。[微软驱动测试签名](https://learn.microsoft.com/windows-hardware/drivers/install/test-signing) [证书创建](https://learn.microsoft.com/powershell/module/pki/new-selfsignedcertificate)

```powershell
$media = 'D:\'
$cert = New-SelfSignedCertificate -Type CodeSigningCert `
    -Subject 'CN=M1136 Print Catalog Lab' -CertStoreLocation Cert:\CurrentUser\My `
    -KeyExportPolicy NonExportable -HashAlgorithm SHA256
$publicCert = Join-Path $env:TEMP "m1136-$($cert.Thumbprint).cer"
Export-Certificate -Cert $cert -FilePath $publicCert
Import-Certificate -FilePath $publicCert -CertStoreLocation Cert:\LocalMachine\Root
Import-Certificate -FilePath $publicCert -CertStoreLocation Cert:\LocalMachine\TrustedPublisher
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File (Join-Path $media 'sign_catalog.ps1') `
    -OutputDirectory C:\M1136-SignedPrint -CertificateThumbprint $cert.Thumbprint
```

签名和成员核验通过后，使用 `C:\M1136-SignedPrint\driver` 执行驱动存储、Spooler 安装和文件端口验收。完成回滚后按本次指纹移除实验室证书。用本目录的 `build_media.py` 可从现有 GDI 介质目录、候选清单、固定 SDK/WDK 包和 7-Zip 重建 ISO。[Spooler 验收步骤](../print-spooler-gdi/REPORT.md)

微软签名工具的原生执行、实际 CAT 生成及签名、驱动安装和回滚仍待完整 LTSC 来宾验证。[外置来宾](../windows-lab-external/REPORT.md)
