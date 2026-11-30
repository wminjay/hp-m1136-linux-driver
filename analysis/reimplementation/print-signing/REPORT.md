# Windows 打印候选的目录签名介质

## WIA 0.2.0.8 原生目录签名与驱动存储

基线为 `956f480`。主机核对 WIA 0.2.0.8 两架构构建收据的源码摘要，以及 INF 和四个 DLL 的候选文件摘要。隔离 x64 WinPE 19041 的 InfVerif 和 Inf2Cat 均退出 0，后者为 Windows 10 21H2 x86/x64 生成 2,708 字节的 `m1136wia.cat`。Inf2Cat 无错误或警告，InfVerif 保留空 `Scan.Events` 节的 2083 警告。主机安装包模型通过 7 项。[WDK 退出码](../../../toolchain/windows-driver-lab/wia-native-catalog.pEEdiz/export/result.txt) · [InfVerif 日志](../../../toolchain/windows-driver-lab/wia-native-catalog.pEEdiz/export/infverif.log) · [Inf2Cat 日志](../../../toolchain/windows-driver-lab/wia-native-catalog.pEEdiz/export/inf2cat.log)

使用一次性 WIA 测试证书签名后，主机核对五个目录成员及签名前后相同的成员表。Windows WinVerifyTrust 在临时信任登记后验证 INF、两架构 WIA 微型驱动和两个图像滤镜，五项均返回 0。未建立信任和修改一个 DLL 字节的对照分别返回 `0x800B0109`、`0x800B0100`。SetupAPI 暂存 x64 驱动与滤镜，逐字节校验后撤销 `oem0.inf` 和存储副本。暂存前后驱动清单一致，临时证书从两个存储移除。完整 Windows 上的 PnP 绑定、WIA 服务和应用扫描仍待验收。[签名与成员摘要](../../../toolchain/windows-driver-lab/wia-native-catalog.pEEdiz/catalog-verification.json) · [来宾回执](../../../toolchain/windows-driver-lab/wia-native-catalog.pEEdiz/verify-export/result.txt) · [暂存和回滚](../../../toolchain/windows-driver-lab/wia-native-catalog.pEEdiz/verify-export/store.log)

## Windows 签名信任与驱动存储

基线为 `549c9e6`。隔离 x64 WinPE 19041 中，用原生 WinVerifyTrust 检查前一轮的测试签名目录。证书工具按公开证书的 SHA-256 核对输入，仅在指定 WinPE 磁盘上临时登记 Root 和 TrustedPublisher，指纹错误的调用退出 1。驱动文件与上一轮的签名候选逐字节一致。[证书工具](WinpeTestCertificate.cs) · [Windows 原生验证探针](WinpeCatalogMember.cs) · [Windows 目录成员 API](https://learn.microsoft.com/en-us/windows/win32/api/wintrust/ns-wintrust-wintrust_catalog_info)

在信任登记前，原始处理器 DLL 的目录校验返回 `0x800B0109`。登记后 INF、SDD 和 x86/x64 的六个 DLL 均返回 0。代码区改动一字节的处理器 DLL 返回 `0x800B0100`。核对两个证书存储均已移除该临时证书。[控制台](../../../toolchain/windows-driver-lab/print-signed-store.T5De8j/verify-result.png) · [结果摘要](../../../toolchain/windows-driver-lab/print-signed-store.T5De8j/verification.json) · [原生回执](../../../toolchain/windows-driver-lab/print-signed-store.T5De8j/export/verification/result.txt)

同一来宾通过 SetupCopyOEMInfW 暂存并比较 INF、CAT、SDD 与三个 amd64 DLL。卸载后发布的 `oem0.inf` 和存储副本消失，暂存前后的驱动清单逐字节一致。未信任和篡改对照也能暂存及回滚。SetupAPI 明确记录 WinPE 忽略篡改错误，签名结论来自单独的 WinVerifyTrust 检查。完整 Windows 上的打印驱动注册、队列作业及卸载仍待验收。[驱动存储控制台](../../../toolchain/windows-driver-lab/print-signed-store.T5De8j/store-result.png) · [SetupAPI 记录](../../../toolchain/windows-driver-lab/print-signed-store.T5De8j/export/setupapi.dev.log)

## 打印候选的原生目录与测试签名

基线为 `c62f11d`。从当前候选清单校验后复制全部八个成员。在具备 WMI 和 .NET 的 Windows 10 19041 x64 WinPE 磁盘副本中，使用 WDK 10.0.26100.6584 的 InfVerif `/h /v` 检查 INF。Inf2Cat 使用 `/os:10_VB_X86,10_VB_X64 /verbose` 检查 Windows 10 21H2 两架构并生成 4,004 字节的 `m1136print.cat`。InfVerif 显示 `INF is VALID`，Inf2Cat 的错误和警告均为零。批处理在两条成功分支后显示目录文件。批处理重定向紧挨数字，单独的退出码文件为空。已取回原生工具日志和目录文件。[InfVerif 日志](../../../toolchain/windows-driver-lab/print-native-catalog.DQKu6J/export/infverif.log) · [Inf2Cat 日志](../../../toolchain/windows-driver-lab/print-native-catalog.DQKu6J/export/inf2cat.log) · [控制台](../../../toolchain/windows-driver-lab/print-native-catalog.DQKu6J/result.png) · [微软 Inf2Cat 目标列表](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/inf2cat)

主机使用一次性代码签名证书为目录签名，私钥随临时目录清理。签名验证通过，目录中的成员表与未签名目录逐字节相同。六个 DLL 的 Authenticode SHA-256 与目录匹配。主机工具仅支持其识别的文件类型，INF 和 SDD 改用原始文件 SHA-256 与签名目录成员表核对。目录正好包含八个预期成员。修改处理器 DLL 代码区一个字节的对照未通过验证。测试签名包与公开证书保存在本地。完整 Windows 的签名信任、驱动注册、实际队列与卸载仍待验收。[签名与成员摘要](../../../toolchain/windows-driver-lab/print-native-catalog.DQKu6J/catalog-verification.json) · [测试签名包目录](../../../toolchain/windows-driver-lab/print-native-catalog.DQKu6J/test-signed/) · [篡改对照](../../../toolchain/windows-driver-lab/print-native-catalog.DQKu6J/verify/modified-processor.log)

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
