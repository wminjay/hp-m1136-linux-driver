# 独立 WIA 扫描器安装候选

## 0.2.0.10 测试签名与 USBSCAN 绑定

包含扫描占用保护的 0.2.0.10 在 x64 WinPE 通过原生 InfVerif 和 Inf2Cat。InfVerif 保留空 `Scan.Events` 节的 2083 警告。Inf2Cat 为 Windows 10 21H2 x86/x64 生成目录。使用 14 天自签测试证书签署目录，未加时间戳。WinVerifyTrust 接受 INF 与四个 DLL，拒绝未信任证书和单字节改动的 DLL。驱动暂存、成员核对、撤销及证书移除通过，驱动清单恢复。首次信任验证因测试证书主题与脚本预置值不同而退出，复验使用实际主题并保留证书 SHA-256 核对。[原生目录](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/catalog-export/WiaDepthCat/result.txt) · [信任与暂存](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/trust-retry-export/WiaDepthTrust/result.txt) · [签名回执](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/signed/verified-catalog.json)

x64 WinPE 安装了新签名包并绑定虚拟 `MI_02`。System32 中的微型驱动和滤镜与签名包逐字节一致，两个 COM 类均能激活。新版采集探针经 USBSCAN 完成取消、BMP、彩色 RAW、线稿 RAW 和灰度 RAW，随后卸载并核对注册和文件清理。完整 Windows 的 WIA 服务和实体扫描仍待验收。[绑定与回滚](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/binding-retry-export/Contend/result.txt) · [WIA 与 TWAIN 竞争](../twain-production-winpe/REPORT.md#拦截-wia-与-twain-的并发扫描)

x86 WinPE 也安装了同一 0.2.0.10 包。虚拟 `MI_02` 显示 Started，System32 中的两个 DLL 与签名包逐字节一致。COM 激活、USBSCAN 取消后重试、四种图像及卸载回滚均通过。x86 WinPE 登记证书返回 `0x80070005`，目录签名信任沿用 x64 原生核验。[x86 绑定核验](../../../toolchain/windows-driver-lab/wia-guard-x86.ZCQ5mW/verification.json) · [PnP 设备记录](../../../toolchain/windows-driver-lab/wia-guard-x86.ZCQ5mW/export/Contend/image.log)

## 0.2.0.9 对应源码与隔离重建

打包器新增 `--include-source`，从经核对的两种架构构建回执收录微型驱动、USB 采集、图像滤镜、资源、探针和构建脚本，并把源码清单与候选 `PACKAGE.json` 的摘要绑定。缺少资源脚本和额外输入的回执均在创建输出目录前被拒绝。旧参数仍生成逐字节相同的二进制候选 ZIP。27 项相关主机回归通过。[打包器](../../../tools/package_wia_scanner.py) · [重建说明](SOURCE.md)

64 份源码和说明逐项核对后，从最终 ZIP 解包到隔离目录，重建 x86/x64 微型驱动、图像滤镜及四个探针。探针、重打包的源码 ZIP 和未签名候选 ZIP 均与原件逐字节一致。INF 和四个 DLL 也与 WinVerifyTrust 验收的签名目录成员一致。完整 Windows WIA 服务和实体扫描仍待验收。[源码 ZIP](../../../toolchain/windows-driver-lab/wia-corresponding-source.Ax83rK/final/m1136-wia-scanner-source.zip) · [重建核验](../../../toolchain/windows-driver-lab/wia-corresponding-source.Ax83rK/verification.json)

## 0.2.0.9 测试签名与驱动存储回滚

在隔离 x64 WinPE 中，原生 WDK InfVerif 和 Inf2Cat 均返回 0。Inf2Cat 为 Windows 10 21H2 x86 和 x64 生成目录，无错误或警告。InfVerif 仍报告空 `Scan.Events` 节的 2083 警告。签名沿用完整的原生目录成员表。主机逐项核对 INF 文件摘要和四个 DLL 的 Authenticode 摘要，五个源文件也与 0.2.0.9 构建清单逐字节一致。用 14 天自签测试证书签署目录，未加时间戳。[InfVerif](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/catalog-export/WiaDepthCat/infverif.log) · [Inf2Cat](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/catalog-export/WiaDepthCat/inf2cat.log) · [签名目录回执](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/signed/verified-catalog.json)

临时登记证书后，Windows WinVerifyTrust 核对五项均返回 0。登记前和移除后均返回 `0x800B0109`。x64 微型驱动代码区改动一字节的对照返回 `0x800B0100`。SetupAPI 暂存同一候选并核对存储副本，撤销 `oem0.inf` 后的驱动清单与暂存前逐字节一致。证书已从两个存储移除，隔离来宾已关闭。[原生校验与回滚摘要](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/native-verification.json) · [驱动存储原始回执](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/verify-export/WiaDepthTrust/store.log)

双架构签名介质读回 30 个文件。实际验收脚本的 `Read-SignedWia` 预检接受签名目录、INF、两个微型驱动和两个滤镜。安装和证据核验的 26 项主机回归通过。0.2.0.9 在完整 Windows 上的 PnP 绑定、WIA 服务、应用下载和实体扫描仍待验收。[验收介质](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/signing-media/media-result.json) · [PowerShell 预检](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/powershell-preflight.json)

x64 WinPE 随后把同一签名包绑定到虚拟 M1136 的 `MI_02`。设备状态为 Started，服务为 `usbscan`。从 System32 读回的两个 DLL 与签名包逐字节相同，两个 COM 类都能创建。通过已绑定 USBSCAN 的采集探针核对跳过、取消和四份完整输出，BMP 为 78 字节，彩色 RAW 为 104 字节，1 位和 8 位 RAW 各为 88 字节。虚拟 USB 记录确认五次释放。采集探针提供 WIA 属性和回调。[设备回执](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/binding-fixed-export/WiaDepthBind/during-image.log) · [采集回执](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/binding-fixed-export/WiaDepthBind/scan.log)

首轮批处理调用了该 WinPE 缺少的 `findstr`，安装成功后未执行绑定验收。关闭隔离来宾后，从原始磁盘启动新快照，用 `find` 重跑。复验卸载并删除 `oem0.inf`，两个 COM 项和 DLL 均已移除，驱动清单恢复，临时证书已撤销，测试签名启动项已关闭。来宾已关机。[首轮控制台](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/binding-first-result.png) · [复验摘要](../../../toolchain/windows-driver-lab/wia-depth-signing.yUbsNW/binding-verification.json)

x86 WinPE 也用同一目录和候选包绑定了虚拟 `MI_02`。USBSCAN 已启动，从 System32 读回的两个 x86 DLL 与签名包一致，两个 COM 类均能激活。USBSCAN 探针通过跳过、取消、BMP、彩色 RAW、1 位 RAW 和 8 位 RAW。夹具记录五次 START、一次取消和五次 RELEASE。卸载后两个 COM 类和 DLL 均已移除，驱动清单与安装前逐字节一致。[x86 回执](../../../toolchain/windows-driver-lab/wia-depth-pnp-x86.2VvJfw/binding-verification.json) · [扫描日志](../../../toolchain/windows-driver-lab/wia-depth-pnp-x86.2VvJfw/export/Wia09X86/scan.log)

x86 来宾写入本机证书存储返回 `0x80070005`，SetupAPI 记录签名者为 Unclassified。本次包信任由独立的 x64 WinVerifyTrust 核验。初次批处理在缺少 `findstr` 的来宾里退出，换用 `find` 后完成。本次未运行完整 WIA 服务或实际扫描仪。[首轮控制台](../../../toolchain/windows-driver-lab/wia-depth-pnp-x86.2VvJfw/runtime.png) · [SetupAPI](../../../toolchain/windows-driver-lab/wia-depth-pnp-x86.2VvJfw/export/Wia09X86/setupapi.dev.log)

## 测试签名候选在 x86 WinPE 的绑定与回滚

在隔离的 x86 WinPE 19041 来宾中补入原版 `sti.inf`、`usbscan.sys` 和 `wiaservc.dll`。PnPUtil 将与 x64 验收逐字节相同的 0.2.0.8 测试签名包绑定到虚拟 M1136 的 `MI_02`，发布为 `oem0.inf`。设备状态为 Started，注册表服务为 `usbscan`。来宾写入测试证书返回 `0x80070005`，SetupAPI 将签名者列为 Unclassified。签名信任的验证见 x64 的原生 WinVerifyTrust 回执。[安装回执](../../../toolchain/windows-driver-lab/wia-signed-pnp-x86.C6rEU3/export/install.log) · [SetupAPI 回执](../../../toolchain/windows-driver-lab/wia-signed-pnp-x86.C6rEU3/export/setupapi.dev.log) · [签名信任](../print-signing/REPORT.md#wia-0208-原生目录签名与驱动存储)

首次 COM 探针将微型驱动的 CLSID 抄错，返回 `0x80040154`。探针改用生产共享标识后，`CoCreateInstance` 为微型驱动和滤镜各取得一个 IUnknown 引用并释放。采集探针通过已绑定的 USBSCAN 完成跳过、取消与释放，并取得 78 字节 BMP 和 104 字节 RAW。两次完整采集均到达 100%，夹具记录确认取消后的两次采集分别释放端口。采集探针提供 WIA 回调和属性，来宾缺少 `stisvc` 注册。完整 Windows 的 WIA 服务和应用仍待验收。[COM 探针](../../../test_wia_pnp_com_win32.c) · [激活回执](../../../toolchain/windows-driver-lab/wia-signed-pnp-x86.C6rEU3/export/activation-corrected.log) · [采集回执](../../../toolchain/windows-driver-lab/wia-signed-pnp-x86.C6rEU3/export/scan.log) · [USB 记录](../../../toolchain/windows-driver-lab/wia-signed-pnp-x86.C6rEU3/fixture.log)

PnPUtil 卸载并删除 `oem0.inf` 成功，两个 COM 类和 DLL 均已移除。来宾缺少 `fc`，因此导出卸载前后的驱动清单并在主机用 `cmp` 确认逐字节相同。实验来宾已关闭。本轮未执行实扫，用纸 0 张。[卸载回执](../../../toolchain/windows-driver-lab/wia-signed-pnp-x86.C6rEU3/export/result.txt) · [核验摘要](../../../toolchain/windows-driver-lab/wia-signed-pnp-x86.C6rEU3/verification.json)

## 签名 WIA 候选在 x64 WinPE 的实际绑定

基线为 `d704000`。在 x64 WinPE 19041 的隔离磁盘副本中，将已测试签名的 WIA 0.2.0.8 交给 PnPUtil，并接入带合成序列号的虚拟 M1136。第一轮缺少 `sti.inf` 和 `usbscan.sys`，包可暂存但无法绑定。补入 Windows 10 安装映像的原版文件后，`MI_02` 选中 `oem0.inf`，USBSCAN 因 `0xC0000428` 未启动。随后在副本启用测试签名并重启，用同一 USBSCAN 二进制的已测试签名版本重新验收。主机对照两份 USBSCAN 的 Authenticode 摘要相同，生产 WIA INF 和 DLL 保持原签名包字节。[首轮输出](../../../toolchain/windows-driver-lab/wia-signed-pnp.iiNvXM/bind-result.png) · [补齐依赖结果](../../../toolchain/windows-driver-lab/wia-signed-pnp.iiNvXM/inbox-result.png) · [USBSCAN 摘要](../../../toolchain/windows-driver-lab/wia-signed-pnp.iiNvXM/usbscan-authenticode.txt)

PnPUtil 显示虚拟 `MI_02` 已启动，注册表服务为 `usbscan`。实际 COM 注册的两个扩展字符串均指向候选 DLL。WinPE 初次激活微型驱动返回 `0x8007007E`。补齐安装映像中的 `wiaservc.dll` 后，`CoCreateInstance` 为微型驱动和滤镜各取得一个 IUnknown 引用并释放。探针随后通过已绑定 USBSCAN 验收跳过、取消和重试，从夹具取得 78 字节 BMP 与 104 字节 RAW，像素和进度均通过。来宾缺少 WIA 的 `stisvc` 注册，采集探针提供 WIA 回调及属性，完整 Windows 的 WIA 服务与客户端仍待验收。[COM 激活](../../../toolchain/windows-driver-lab/wia-signed-pnp.iiNvXM/activation-final.png) · [采集结果](../../../toolchain/windows-driver-lab/wia-signed-pnp.iiNvXM/export/scan-probe.log) · [USB 记录](../../../toolchain/windows-driver-lab/wia-signed-pnp.iiNvXM/fixture.log)

PnPUtil 卸载 `oem0.inf` 并删除驱动包，前后第三方驱动清单一致。两个 COM 注册和 DLL 均已移除，临时证书从两个信任存储清理，测试签名启动项已关闭。本轮仅使用虚拟夹具，用纸 0 张。[原生回执](../../../toolchain/windows-driver-lab/wia-signed-pnp.iiNvXM/export/result.txt) · [核验摘要](../../../toolchain/windows-driver-lab/wia-signed-pnp.iiNvXM/verification.json)

## 0.2.0.1 接入独立图像滤镜

Windows 10 x86 和 amd64 候选将微型驱动和滤镜一起放入本机 System32。INF 用独立 UI 类连接滤镜 CLSID，并声明 Apartment 线程模型。两架构滤镜 DLL 与此前通过 WinPE 像素验收的版本逐字节一致。签名介质收录两份滤镜 DLL，签名脚本检查目录对两个文件的覆盖，安装探针核查滤镜注册、文件摘要和卸载后残留。[INF](../../../driver_reimplementation/native/m1136wia.inf) · [微软滤镜注册](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/installing-an-image-processing-filter) · [微软 WIA 跨架构说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/32-bit-and-64-bit-wia-interoperability)

x64 WinPE 的 WDK 10.0.26100.6584 InfVerif 对新 INF 运行 /info 和 /h /v，均返回零。工具识别 x86、amd64、最低系统 10.0 和 MI_02，报告空 Scan.Events 的 2083 警告。无效 ClassGUID 对照返回 1627，报 1010。主机 16 项回归通过，两次重打包 ZIP 逐字节一致，打包器拒绝交换两架构滤镜。新旧签名 ISO 分别读回 30 和 28 个文件。PowerShell 脚本通过语法检查，替身签名工具验证新包五个驱动成员，缺少滤镜的回执被拒绝。[控制台抄录](../../../toolchain/windows-driver-lab/wia-filter-install.xpfIrl/infverif-console-transcription.txt) · [签名脚本测试](../../../toolchain/windows-driver-lab/wia-filter-install.xpfIrl/powershell-result.txt) · [未签名候选包](../../../toolchain/windows-driver-lab/wia-filter-install.xpfIrl/package/m1136-wia-scanner-unsigned.zip)

新版候选的实际目录生成、签名、完整 Windows 安装、WIA 下载自动加载和实扫待验收。

本轮新增扫描器的实际安装接线与可重建候选包。**完整驱动仍未完成，新增Windows安装/卸载次数为0。** 当前包未生成CAT、未签名、未通过WDK InfVerif，不能称为可部署发行物。

## 可运行功能与接线变化

新增`driver_reimplementation/native/m1136wia.inf`，针对`USB\VID_03F0&PID_042A&MI_02`的Windows 10 x86/x64桌面安装模型，使用系统`sti.inf`的USB设备与服务节。分别从x86/x64目录复制对应生产WIA模块到原生系统目录，注册类工厂及设备USDClass/CreateFileName；平板DeviceData与生产初始化代码使用的名称、格式一致。不复制微软USBSCAN文件，不安装额外内核服务、启动程序或原厂界面扩展。此安装接线依据[微软WIA INF文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/inf-files-for-wia-devices)和[架构来源目录文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/inf-sourcedisksfiles-section)，硬件标识也与本地原INF及当前USB后端一致。

生产WIA类工厂改用本项目生成的独立CLSID `{E58A949C-F7CB-4450-8420-B3FBF851060A}`。标准WIA/STI接口IID未变，原厂CLSID不再被本模块接受；这是明确的安装身份适配差异，不宣称二进制类身份相同。新增共享`wia_identity.h`，同步生产核心、Windows ABI客户端、INF与构建源码清单，避免注册覆盖原厂COM类。安装到同一MI_02设备仍会替换该设备当前驱动绑定，不能据独立CLSID宣称两个驱动可同时拥有该接口。

Windows x64 WIA服务加载x64 minidriver，系统负责与32位应用互通；候选不向SysWOW64额外注册32位服务。依据[微软64位WIA组件](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/64-bit-wia-driver-components)及[32/64位互通说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/32-bit-and-64-bit-wia-interoperability)。当前INF采用传统HKCR桌面注册，未宣称Universal/DCH隔离合规或Windows 11认证。

新增打包器`tools/package_wia_scanner.py`，在输出目录创建前核对源码/构建哈希、精确硬件与目标架构、INF引用、原生DLL机器类型/导出和独立类标识；拒绝混用两架构或旧源码产物。该检查针对本项目固定INF，不是完整INF解析器或微软InfVerif。构建/打包不会注册组件、修改主机驱动或运行PE。后续签名、安装、确切oem编号备份与卸载/恢复步骤见[WINDOWS-SCANNER.md](../../../driver_reimplementation/WINDOWS-SCANNER.md)。DllRegisterServer不承担本包的PnP注册。

## 验证结果

- 本机COM优化及ASan/UBSan两项通过，新增原厂CLSID拒绝断言，保留标准接口、合成服务路由、分配/释放和并发引用检查。6项安装检查另覆盖错误设备接口、跨家族PID/通配符、错误类标识、错误架构目录、缺失内核服务引用和额外安装节。
- 从仅含61项源码/说明/许可证的ZIP解压到隔离目录，重新运行上述8个方法通过，并重建两架构模块/客户端共4份PE，全部逐字节一致。用重建产物再打包，候选ZIP也完全一致；交换两个架构构建目录被拒绝且没有创建候选输出目录。
- 当前PE静态检查通过：DLL各5个原名/序号导出，独立CLSID在实际模块中；机器类型、ASLR/NX、DLL重定位、x64异常表、无TLS/延迟导入及实际系统导入已核对。没有Windows原生COM/WIA服务加载或执行。
- Pi普通uid1000/ARMv6/4字节指针运行当前55项源码。125条编译/运行命令、3个ELF、96个合成采集场景、25个项目操作场景及46份独立BMP/RAW解码全部通过，含33条COM方法路由、180次属性请求和4000次并发引用循环。SSH返回0、stderr为空，用时259.33秒，远程目录`/home/jamie/m1136-driver-builds/wia-item-actions-20261128-191355-979c32`。无root、真实USB、服务修改、真实删除或扫描。见`pi-verified.json`与原始SSH收据。
- 旧870项源码中，5项有保存前版本的必要修改（GOAL、生产类身份、两客户端/fixture、WIA构建器）；其余865项不变。上一轮2744份封存证据重新逐项核验未变，旧源码/产物包未修改。本轮没有重跑不受影响的TWAIN/打印回归。

## 当前交付

| 文件 | 字节 | SHA256 |
|---|---:|---|
| `package-01/m1136-wia-scanner-unsigned.zip` | 79481 | `3fb5aa6492008d2d6e850b5891d358f9dd98e75770c5e5865982a7b97b3709f3` |
| `delivery-01/m1136-wia-scanner-source.zip` | 120254 | `b476e17eac938249458359932ffec3442c51027bc7713dd226df880f7d578736` |
| x86 WIA DLL | 65536 | `46f0cd09b77a45fddacacf262f52b2931e2c2ea9017e16688005ac1467aaccc2` |
| x64 WIA DLL | 75776 | `2b9c325eb93fa86252617ec3975895bbeda42e343d68dc47762dbb04ac7e8819` |

`audit-result.json`保留实际导入和当前构建核验；`delivery-result.json`记录归档/源码重建；`before/`保留修订基线。包不含原厂商业文件、微软系统二进制、真实图像、测试账号或凭据。候选包不是整个驱动，源码包的隔离回归范围是所列8个本机方法，不宣称含Pi全部采集fixture的重跑入口。

## 完整目标仍开放

WDK InfVerif、CAT/签名、真实Windows驱动排名/安装、WIA设备发现/系统UI/原生服务/真实端口，以及卸载后的COM/文件清理和旧驱动恢复仍未验证。当前取消/并发的完整原厂语义、SDK全部算法、TWAIN完整UI、打印其他模式、EWS/内核、真实非敏感实扫、整包许可/安装/回滚/长期恢复继续按GOAL.md推进。未对暂停的原Windows测试机做任何修改，也未因用户尚未确认非敏感原稿而执行扫描START。
