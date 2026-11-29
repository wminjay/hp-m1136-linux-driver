# Windows 打印候选的目录签名介质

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
