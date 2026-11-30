# 外置盘上的完整 Windows 验收环境

## 加入 WIA 0.2.0.10 和新版 TWAIN 的合并验收介质

合并 ISO 包含打印 0.1.1.1、WIA 0.2.0.10 的双架构候选与 COM 探针，以及通过虚拟 USBSCAN 竞争复验的新版 TWAIN 和官方 DSM 2.5.1。主机读回并逐项核对 91 个文件。九份 PowerShell 脚本通过语法解析，打印和 WIA 的实验签名包通过只读预检。ISO SHA-256 为 `7e7ef762fa66f18dafdf6ddb9810774343260e937b69c436f9e5dce5cdc9e54e`。完整 Windows 来宾的实际安装和应用验收仍待执行。[验收 ISO](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/full-acceptance/m1136-windows-acceptance.iso) · [读回清单](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/full-acceptance/media-result.json) · [签名预检](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/combined-preflight.json)

## 打印 0.1.1.1 与 WIA 0.2.0.9 合并验收介质

合并 ISO 使用打印 0.1.1.1 的最新队列验收脚本、WIA 0.2.0.9 的同版双架构 COM 探针，以及经官方 DSM 和 WinPE USBSCAN 验证了 FILE、MEMORY 和 NATIVE 的两架构 TWAIN 包。新版构建入口接受明确指定的 TWAIN 包摘要，沿用已有默认摘要及官方 DSM 的固定摘要。实际构建拒绝不匹配的默认摘要、错误摘要和非法摘要格式，三种情况均在创建输出目录前退出。[构建入口](../print-signing/build_acceptance_media.py) · [TWAIN 验收](../twain-production-winpe/REPORT.md#winpe-经-usbscan-的文件和内存传输)

主机从 ISO 读回并核对 91 个文件。九份 PowerShell 脚本通过语法解析，实际签名包通过打印 x86/x64 与 WIA 的只读预检。ISO SHA-256 为 `7928d1a38eaa71f8e47da54e8595d3e600e8568337a9a486ff892810d6896dc3`。完整 Windows 来宾中的队列、WIA 服务和 TWAIN 应用实测仍待执行。[验收 ISO](../../../toolchain/windows-driver-lab/wia-depth-pnp-x86.2VvJfw/full-acceptance/m1136-windows-acceptance.iso) · [读回清单](../../../toolchain/windows-driver-lab/wia-depth-pnp-x86.2VvJfw/full-acceptance/media-result.json) · [签名预检](../../../toolchain/windows-driver-lab/wia-depth-pnp-x86.2VvJfw/combined-preflight.json)

## WIA COM 独立验收入口

合并介质打包了 WIA 0.2.0.5 两架构的直接调用探针。构建时核对探针的 PE 架构、当前探针源码摘要，以及与探针一同构建的微型驱动与候选的摘要。来宾入口从只读介质将本机架构的两个二进制暂存到新目录，核对摘要后运行。探针直接检查类工厂锁、接口存活期间的卸载判断及释放后的卸载。脚本保留退出码、日志与暂存文件清理回执。主机通过 `--wia-com-manifest` 核对介质、实际二进制和导出回执。这个阶段可以在签名、安装及实体设备测试之前运行。[Windows 验收命令](../print-signing/WINDOWS-LAB.md) · [COM 卸载契约](https://learn.microsoft.com/en-us/windows/win32/api/combaseapi/nf-combaseapi-dllcanunloadnow)

ISO 读回核对 87 个文件，SHA-256 为 `4f9e28d0f2c7b2eb2f6511ea6bcc67a90c2312873f898c4e70728664b9c2fa72`。PowerShell 模型覆盖 x86/x64 成功、缺失依赖、错误日志、超时和二进制篡改。构建拒绝错配架构。模型中的退出结果来自替身，完整 Windows 的实际运行待确认。[启动脚本模型](../../../toolchain/windows-driver-lab/wia-com-acceptance.fTMBpi/launcher-model.txt) · [架构错配记录](../../../toolchain/windows-driver-lab/wia-com-acceptance.fTMBpi/swapped.txt) · [新版 ISO](../../../toolchain/windows-driver-lab/wia-com-acceptance.fTMBpi/acceptance/m1136-windows-acceptance.iso)

主机 25 项相关回归通过。两架构的合成证据经介质导出后通过主机核验，缺失依赖、错误日志和超时三份导出被拒绝。Pi 上的实体打印机仍显示先前 USB 地址，扫描占用仍在。[x86 核验](../../../toolchain/windows-driver-lab/wia-com-acceptance.fTMBpi/verify-x86.txt) · [x64 核验](../../../toolchain/windows-driver-lab/wia-com-acceptance.fTMBpi/verify-x64.txt)

## 创建外置副本

基线为 `fda418a`。Mac 系统数据卷只有 11 GiB 可用，项目所在外置卷有 552 GiB 可用。使用 UTM 4.7.5 的本地导出，将关机状态下的 `M1136 Driver Lab Fresh x64` 复制到项目的 `toolchain/windows-driver-lab/M1136 Driver Lab External x64.utm`。在首次注册前，为副本赋予新的配置名称和 UUID `A4835053-A6BF-4AE5-BF95-F5F609DBA7CC`。UTM 的 File → Open 将它注册为指向外置盘的快捷项。[UTM 导出和迁移说明](https://docs.getutm.app/basics/actions/)

UTM CLI 确认旧机 `BDC3CA04-069D-4028-8525-97170877F939` 仍暂停，来源测试机 `BB16D57D-EDD3-4CC4-BFEB-16CC5A46B71A` 仍关机。外置副本继承 x86-64 Q35、2 核、4 GiB 内存、64 GiB 虚拟盘和 UEFI。复制的磁盘文件初始占用 1.9 GiB。已读取副本配置，确认没有虚拟网卡、主机目录、剪贴板或主机 USB 共享。

首次从副本磁盘引导时进入 UEFI Shell。可见前次中断安装留下的 GPT 分区。随后仅为副本挂载此前核验过的微软 Windows 10 Enterprise LTSC 2021 x64 评估镜像，并从只读光驱启动 Windows Setup。镜像 SHA-256 为 `e4ab2e3535be5748252a8d5d57539a6e59be8d6726345ee10e7afd2cb89fefb5`。[来源镜像和既有机器记录](../windows-lab-fresh/REPORT.md)

副本安装程序已选定非 N 的 x64 LTSC 评估版，当前停在 2021 年 6 月版微软许可页，勾选框仍为空。先前确认针对来源测试机。外置副本拥有不同的虚拟机标识和磁盘副本，电脑操作工具要求在此处接受具法律约束力的条款前取得当次确认。

## 原测试机的外置 NVMe 试装

在外置卷创建 64 GiB 稀疏空盘。关闭尚未确认的 UTM 移动对话框，在同一台 `M1136 Driver Lab Fresh x64` 上将该映像设为可写的外置 NVMe。原 IDE 磁盘仍留在虚拟机包内，试验时设为只读并取消来宾磁盘接口。启动时 UTM 4.7.5 报告 `Device 'drive…' is not removable`，Windows 安装环境未启动。UTM 的图形界面接受此组合，但启动时的可拆卸介质插入与 QEMU 的 NVMe 固定磁盘接口不兼容。[UTM 磁盘文档](https://docs.getutm.app/settings-qemu/drive/drive/) · [UTM 4.7.5 磁盘参数实现](https://github.com/utmapp/UTM/blob/048ca7498ea3a374439149d51739d94c5300bcda/Configuration/UTMQemuConfiguration%2BArguments.swift)

卸载候选映像和空槽后，已恢复原 IDE 磁盘与光驱配置。原测试机仍为停止状态，外置空盘首尾各 8 KiB 仍为零，分配的块数保持 32。后续正式安装仍可在获准迁移原测试机后继续，或在具备对外置副本的许可确认后继续。[恢复后虚拟机状态](../../../toolchain/windows-driver-lab/utm-external-target.vHNy4w/vm-after.txt) · [外置空盘记录](../../../toolchain/windows-driver-lab/utm-external-target.vHNy4w/raw-after.txt)

## 打印验收介质

在同一外置卷准备了 `print-spooler-native.27YtIK/m1136-spooler-validation.iso`。介质包含当前候选包、微软 WDK InfVerif 10.0.26100.6584 和用于查询 Spooler、stisvc 及检查打印 INF 的批处理。以 7-Zip 读回比对，ISO 内 10 个文件与输入逐字节一致。ISO SHA-256 为 `b338dac893f2a684fa068a2f19599eef9d40f8d42bf51f8b6d8da004a069349c`。介质和虚拟机留在本地忽略目录。[打印候选报告](../print-imf-halftone/REPORT.md) [WDK 工具来源](../windows-infverif/REPORT.md)

系统安装、来宾中的探测、队列注册和应用回调仍待验证。

## 一张介质运行打印、WIA 和 TWAIN 验收

新版介质加入离线证据导出脚本。为外置来宾准备了独立的 128 MiB MBR/FAT32 原始磁盘。导出脚本核对卷标和一次性分配的标记，将选定的原始打印数据、日志和回执复制进新目录，并记录缺失项及 SHA-256。Mac 可只读挂载该磁盘，由验证工具核对完整清单。磁盘及本次标记留在项目私有目录。[导出操作说明](../print-signing/WINDOWS-LAB.md) · [Mac 核验工具](../../../tools/verify_windows_evidence.py) · [Microsoft Get-Volume 说明](https://learn.microsoft.com/en-us/powershell/module/storage/get-volume)

Mac PowerShell 在磁盘副本上完成合成二进制和日志导出。排除 Mac 写入模拟产生的 AppleDouble 元数据后，重新只读挂载，两份输出与原文件逐字节相同。错误标记、旧目录、修改数据、额外文件和重复清单项分别被拒绝。新增导出入口后的 ISO 有 77 个文件，解包均匹配，SHA-256 为 `966f825f6c2b85339b9bcd7eee58c23f0a30b16913db89fbc696482c94213b30`。外置来宾尚未连接导出盘，原生 Windows 写盘仍待验收。[现行 ISO](../../../toolchain/windows-driver-lab/windows-export-media.PcEBhi/guest/m1136-windows-acceptance.iso) · [模拟回执](../../../toolchain/windows-driver-lab/windows-export.Fk12MC/roundtrip-receipt.json)

现行介质加入 WIA 安装、平板属性及回滚验收脚本。新版 ISO 解包核对全部 76 个文件，大小 16670720 字节，SHA-256 为 `1dc1a33352a1c5d8e7a1fa9867a8d62e1369f4c8d7094b69c3177863dd62ae4f`。来宾手册的四个命令块通过语法解析。[现行 ISO](../../../toolchain/windows-driver-lab/windows-wia-binding-media.pLNoBW/guest/m1136-windows-acceptance.iso) · [WIA 验收](../wia-client-probe/REPORT.md)

合并已核验的打印签名与文件端口测试介质、WIA 签名与属性探针介质，以及现行 x86/x64 TWAIN 数据源。两架构的 TWAIN 探针旁均放置同架构的官方 DSM 2.5.1，并保留许可文本及 TWAIN 候选源码 ZIP。构建入口核对两个原始 ISO、TWAIN ZIP、DSM 和所用 DLL 的固定摘要。使用坏 ZIP 时，构建在创建输出目录前拒绝。[构建入口](../print-signing/build_acceptance_media.py) · [来宾操作说明](../print-signing/WINDOWS-LAB.md)

合并后的 ISO 大小为 16660480 字节，SHA-256 为 `c82d01155f031b8d571bd221e6bfc4a9f433844beb4fd1aa952e4bafdac20a46`。7-Zip 读回和 Mac 只读挂载均核对了全部 75 个文件。来宾说明中的三个命令块通过 PowerShell 语法解析。外置来宾未挂载此 ISO，仍等待本机许可确认。原生工具、签名、Spooler 及实际扫描未运行。[合并 ISO](../../../toolchain/windows-driver-lab/windows-acceptance-media.RZBskM/guest/m1136-windows-acceptance.iso) · [文件摘要](../../../toolchain/windows-driver-lab/windows-acceptance-media.RZBskM/guest/media-result.json)

## 来宾测试签名证书

新版介质提供 PowerShell 入口，在专用来宾创建有效期为 14 天的签名证书。私钥保存在签名账号的个人证书库，两个机器信任库接收公开证书。驱动测试完成后按同一公开证书移除信任及私钥。Mac PowerShell 运行了证书创建、重复清理和第二次导入失败后的回滚，使用模拟的 Windows 证书库。七段来宾命令通过 PowerShell 语法解析。新版 ISO 解包核对 78 个文件，大小 16680960 字节，SHA-256 为 `2089e74d5fccf9c879f0fd8db9d906c3ded0741962aa7676882dd70253a14eef`。Windows 原生证书库、目录签名和驱动安装仍待验收。[来宾操作说明](../print-signing/WINDOWS-LAB.md) · [模拟记录](../../../toolchain/windows-driver-lab/windows-lab-signing-provision.UEq2Ed/check.txt) · [现行介质](../../../toolchain/windows-driver-lab/windows-lab-signing-provision.UEq2Ed/guest/m1136-windows-acceptance.iso)

## 打印与 WIA 导出回执核验

修复验收说明与实际导出不一致的问题。新版仅接收名为 `test-signing.cer` 的公开 X.509 证书。主机核验器可将打印、WIA 签名回执与该证书和各自原始驱动清单核对。打印核验读取 Spooler 完成与回滚回执，匹配作业 ID 和捕获摘要，并独立解码六页。WIA 核验比较候选 DLL 摘要、客户端位数、扫描接口绑定及恢复的 INF 和其他接口记录。[来宾和主机操作说明](../print-signing/WINDOWS-LAB.md) · [主机核验器](../../../tools/verify_windows_evidence.py)

使用新 ISO 解出的 PowerShell 脚本完成合成导出。公开证书逐字节保留，非法证书被拒绝。独立 JBIG 解码核对了 4800×6827 的六页像素和 `1,2,3,1,2,3` 页序，WIA 合成回执匹配 64 位和 32 位客户端。错配的作业 ID、证书指纹、Spooler 状态和恢复 INF 各自被拒绝。新 ISO 解包核对 78 个文件，SHA-256 为 `e6b1811722380f05cddc5145ceb7c4c3f963625b4a71ab24d2804200793b3044`。Windows 原生验收待完整来宾安装。[合成导出](../../../toolchain/windows-driver-lab/windows-evidence-proof.JpQsym/export-test.txt) · [核验结果](../../../toolchain/windows-driver-lab/windows-evidence-proof.JpQsym/verified-good.json) · [现行 ISO](../../../toolchain/windows-driver-lab/windows-evidence-proof.JpQsym/guest/m1136-windows-acceptance.iso)

## TWAIN 日志和回滚回执

新版介质可将 TWAIN 验收结果与打印、WIA 一并导出。来宾脚本按系统架构运行适用探针，记录 `CAP_XFERCOUNT`、关闭操作和探针退出码，校验包内探针、应用本地 DSM 和临时安装的数据源，并确认数据源已移除。主机使用原介质的 TWAIN 清单和 DSM 核对回执。x64 来宾须同时具备 x86 和 x64 证据。[来宾脚本](../print-signing/test_twain_dsm.ps1) · [主机核验器](../../../tools/verify_windows_evidence.py)

Mac PowerShell 使用解包读回的脚本在临时目录运行 x86 和 x64 来宾模型。模型使用实际安装与移除脚本和模拟探针，两组回执经介质内导出器写出并由主机核验。失败探针保留日志并移除数据源，已存在的数据源保持原状。主机回归拒绝缺少 x64 记录、错误的二进制摘要及未确认的回滚。旧打印和 WIA 导出也通过回归。新版 ISO 的 79 个文件均通过 7-Zip 读回核对，SHA-256 为 `87ce3601fe7b4e62c4bb4975d531f9f3a4bb9f0bb85fee4b7c3ab5eeecfe5377`。完整 Windows 来宾的原生运行及实际图像传输仍待验收。[模型结果](../../../toolchain/windows-driver-lab/windows-twain-evidence.6RqsSw/test.txt) · [新版 ISO](../../../toolchain/windows-driver-lab/windows-twain-evidence.6RqsSw/guest/m1136-windows-acceptance.iso)

## 实扫回执核对 USBScan 绑定

基线为 `8db693b`。TWAIN 实扫入口要求指定 M1136 的 `MI_02` 设备实例，并核对它是来宾唯一在场的 M1136 扫描接口。开始测试前、原生采集前及采集结束后检查 USBScan 服务、设备问题代码、父 USB 设备和已绑定 INF。导出回执保留采集前后记录，Mac 核验器将两份记录与同一次 BMP 传输和回滚回执核对。仅枚举的验收仍可在无设备时运行。[来宾脚本](../print-signing/test_twain_dsm.ps1) · [主机核验器](../../../tools/verify_windows_evidence.py) · [Microsoft PnP 属性接口](https://learn.microsoft.com/en-us/powershell/module/pnpdevice/get-pnpdeviceproperty) · [Microsoft USBScan 驱动说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/supported-usb-classes)

从新 ISO 读回的脚本在 Mac PowerShell 运行 x86 和 x64 来宾模型。绑定一致时，x64 模型导出一张合成 BMP 及成对记录，并通过主机复核。重复设备、错误服务和传输后更换 INF 的模型均被拒绝，临时数据源已移除，未生成通过回执。来宾说明的 9 段 PowerShell 命令通过语法解析。ISO 的 79 个文件均逐字节核对，SHA-256 为 `6bc256ee43ad7dd86d575717d95c529986b5f526838c7e2c4aa5716aebfe0e31`。完整 Windows 的 USBScan 实物采集待验收。[读回模型](../../../toolchain/windows-driver-lab/twain-usbscan-evidence.AFTWs5/model.txt) · [主机核验结果](../../../toolchain/windows-driver-lab/twain-usbscan-evidence.AFTWs5/verified-image.json) · [新版验收 ISO](../../../toolchain/windows-driver-lab/twain-usbscan-evidence.AFTWs5/guest/m1136-windows-acceptance.iso)

## WIA USBScan 绑定与恢复

WIA 来宾脚本在运行应用探针前后记录 `MI_02` 的设备实例、USB 父设备、`usbscan` 服务、已发布 INF 和零问题代码。卸载后核对原服务和父设备以及既有 INF、状态、问题代码与兄弟接口记录。若发现父设备或兄弟接口发生变化，脚本保留日志和候选，等待核对现场。主机用 `--wia-usbscan` 要求成对记录、目标一致和原绑定恢复。旧回执仍可使用原有核验入口。[Windows 验收说明](../print-signing/WINDOWS-LAB.md) · [PnP 父设备属性](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/devpkey-device-parent) · [PnP 服务属性](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/devpkey-device-service)

从新版 ISO 读回的脚本通过 28 个 Mac PowerShell 模型，涵盖错误服务、探测后丢失服务、父设备变更、兄弟接口服务变化和恢复错误服务。用介质内导出器将合成的 WIA 应用、RAW 色调和 USBScan 回执写出，经主机严格核验通过。新版验收 ISO 逐字节核对 82 个文件，SHA-256 为 `5fe95b18b96ad242314ef6813a4c49ae464db0a61e35c48ac8d92e212260c494`。Pi 仍报告 USB 地址 6 和原租约，完整 Windows 的原生绑定及实体扫描待验收。[绑定模型](../../../toolchain/windows-driver-lab/wia-usbscan-evidence.cEX14n/binding-model.txt) · [主机核验结果](../../../toolchain/windows-driver-lab/wia-usbscan-evidence.cEX14n/verified-usbscan-model.json) · [新版验收 ISO](../../../toolchain/windows-driver-lab/wia-usbscan-evidence.cEX14n/acceptance/m1136-windows-acceptance.iso)

## WIA 卸载后的定向重新枚举

卸载已绑定的 WIA 候选后，脚本先等待原驱动自动恢复。若原先正常的扫描接口仍无绑定且问题代码为 28，脚本确认 USB 父设备及兄弟接口与事先记录一致、候选已清理，再要求 PnP 重新枚举该 USB 父设备一次。只有原 INF、服务、状态和其他接口都恢复才认定回滚。主机核对回执中的重新枚举退出码和单独导出的日志。[Windows 验收说明](../print-signing/WINDOWS-LAB.md) · [PnPUtil 定向重新枚举语法](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/pnputil-command-syntax#scan-devices)

新版 ISO 读回核对 82 个文件，SHA-256 为 `333b5b1aa1dcddc9740971244e3522ebd0fcfc4aab472f9dec4f7214a4085437`。24 项本机回归和 35 个 PowerShell 模型通过，其中 7 个覆盖重新枚举、命令失败、接口持续未绑定、不同驱动已绑定、父设备或兄弟接口变化、候选包仍在。主机接受完整的合成回执，拒绝缺少日志、只有日志及非零退出码的三份导出，旧回执仍可核验。完整 Windows 的原生回滚待验证。[PowerShell 模型日志](../../../toolchain/windows-driver-lab/wia-rollback-rescan.8q1qfh/binding-model.txt) · [主机核验记录](../../../toolchain/windows-driver-lab/wia-rollback-rescan.8q1qfh/verify-results.txt) · [新版验收 ISO](../../../toolchain/windows-driver-lab/wia-rollback-rescan.8q1qfh/acceptance/m1136-windows-acceptance.iso)

## GDI 打印队列与驱动存储回执

GDI 脚本在注册驱动前核对驱动存储签名目录的摘要。作业前后读回队列的独立驱动、专用本地文件端口、`M1136Imf` 处理器、`IMF` 类型及作业保留状态。卸载后复查同一 INF 的包是否仍在驱动存储。主机 `--print-binding` 选项要求两份观测与签名回执一致，并要求导出 PnPUtil 的添加和删除日志。[Windows 验收说明](../print-signing/WINDOWS-LAB.md) · [Windows 打印队列属性](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-printer)

新版 ISO 的 82 个文件通过读回核对，SHA-256 为 `f80d087c2eed2a93c3e89e0e269ef89ce4341ef5493cf50eeecf754f6091e0d7`。25 项相关回归和 11 个 PowerShell 检查通过。发生端口变化、类型变化或目录文件不匹配时测试失败，出现多个匹配的包时保留现场并记录回滚失败。合成导出中的六页数据逐像素核对通过，缺少日志或绑定不符的导出被拒绝。合成回执使用 Windows 路径分隔符以复现来宾输出。完整 Windows 的 Spooler 注册、队列作业与回滚待验收。[PowerShell 模型](../../../toolchain/windows-driver-lab/print-binding-evidence.hp1AIu/binding-model.txt) · [驱动存储歧义模型](../../../toolchain/windows-driver-lab/print-binding-evidence.hp1AIu/ambiguous-model.txt) · [主机核验结果](../../../toolchain/windows-driver-lab/print-binding-evidence.hp1AIu/good-verified.txt) · [新版验收 ISO](../../../toolchain/windows-driver-lab/print-binding-evidence.hp1AIu/acceptance/m1136-windows-acceptance.iso)

## M1136Imf 打印处理器的注册与回滚

文件端口脚本通过 Winspool 查看当前架构的处理器注册和目录。安装、作业完成及撤销注册前，核对注册指向的 DLL 和签名包对应架构的摘要。安装驱动后如有必要，通过 `AddPrintProcessorW` 补注册。移除队列和驱动后如仍有相同注册，通过 `DeletePrintProcessorW` 移除。预先存在或指向不同 DLL 的注册会让验收失败。主机 `--print-processor` 核验原注册状态、签名成员摘要、最终状态及已有队列绑定证据。处理器目录中的缓存文件保留给 Windows 管理。[Windows 验收说明](../print-signing/WINDOWS-LAB.md) · [Spooler 安装接口](https://learn.microsoft.com/en-us/windows/win32/printdocs/printer-driver-installation-reference) · [Windows 打印配置存储](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-rprn/e81cbc09-ab05-4a32-ae4a-8ec57b436c43)

26 项相关回归、17 个 PowerShell 检查及调用本机 Winspool 替身的 P/Invoke 测试通过。合成打印回执经介质导出后通过主机核验，摘要不符和未清理注册的回执被拒绝。合并 ISO 和打印签名单独 ISO 各读回 83 与 35 个文件，现行合并 ISO SHA-256 为 `bd75da2fdca7ba1e0412bf1e0d89bcbee0fe692ccfd1e1c3dff208a7a7396838`。完整 Windows 的原生注册、打印和回滚待验收。[PowerShell 检查](../../../toolchain/windows-driver-lab/print-processor-lifecycle.2tzknJ/lifecycle-model.txt) · [P/Invoke 替身记录](../../../toolchain/windows-driver-lab/print-processor-lifecycle.2tzknJ/native-call-model.txt) · [主机核验结果](../../../toolchain/windows-driver-lab/print-processor-lifecycle.2tzknJ/good-verified.txt) · [新版验收 ISO](../../../toolchain/windows-driver-lab/print-processor-lifecycle.2tzknJ/acceptance/m1136-windows-acceptance.iso)
