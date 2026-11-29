# EWS 内核：x86 与 Windows 7 构建增量

## EWS 签名验收介质

现有 Windows 签名流程可为一个 EWS 构建目标准备独立介质。打包时核对当前源码、构建收据、INF 的架构和 KMDF 版本，以及 SYS 的 PE 架构、原生子系统和最低系统版本。每张 ISO 只为对应架构和系统运行 Inf2Cat，随后可用已有证书给 `m1136ews.cat` 签名，并验证 INF 和 SYS 都是该目录的成员。[重建与来宾命令](../print-signing/WINDOWS-LAB.md#ews-kernel-catalog) · [微软 Inf2Cat](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/inf2cat) · [微软 PnP 驱动包测试签名](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/test-signing-driver-packages)

Windows 7 和 Windows 10 的 x86/x64 构建，以及新版工具包的 Windows 10 x64 构建，共五张 ISO，每张 24 个文件均已读回核对。PowerShell 模拟覆盖五套目录生成、签名和成员检查，拒绝改动过的收据、目标和 SYS，也覆盖工具未生成 CAT 的情形。打印和 WIA 的共用签名脚本路径通过回归。原生 Inf2Cat、签名验证、设备绑定和回滚仍待完整 Windows 验收，现有 WinPE 缺少 Inf2Cat 所需的 CLR。[五套介质摘要](../../../toolchain/windows-driver-lab/ews-signing.v0UB2O/verified-media.json) · [PowerShell 模拟](../../../toolchain/windows-driver-lab/ews-signing.v0UB2O/final/powershell-result.txt) · [打包失败用例](../../../toolchain/windows-driver-lab/ews-signing.v0UB2O/host-rejections.txt) · [WinPE 对 Inf2Cat 的运行记录](../print-signing/REPORT.md)

## 初始构建记录

**Windows 7/10 的 x86/x64 候选已完成编译、静态分析及结构核对；没有签名、安装、加载或真实 USB 验证。整个驱动仍未完成。** 本轮没有操作 Pi、扫描原稿或恢复/强制停止 Windows 测试机。

## 实际实现

`tools/build_ews_kernel.py` 新增架构、最低系统和工具包版本选择，保留原 Windows 10 x64 默认值。Windows 7 使用官方 downlevel 内核导入库及 KMDF 1.9；Windows 10 使用 1.15。编译器实际引用的 77/78 个头文件摘要也进入构建清单；每个目标生成架构、最低系统和框架版本相符的草稿 INF。

x86 首轮暴露默认 C 调用约定与 WDK `/Gz` 不一致、缺少 HAL 导入库。现使用 stdcall 默认约定并链接官方 `hal.lib`；22 个源码函数的修饰名与观察到的 `ret` 清栈立即数已按参数宽度检查。x86 没有 SEH 处理器并设置 NO_SEH，这不代表异常恢复已经验收。

`ews.c` 对 Windows 7 选择其支持的旧非分页池；Windows 10 保留 NX 池。19041 头文件把 x64 IRQL 查询内联为 MSVC 的 `__readcr8`，clang 20 首轮留下未定义引用；该工具包路径现在明确发出同义的内核 `mov cr8` 指令，现用 26100 默认路径仍用标准系统 API。没有提供用户态访问内核寄存器的入口。

## 当前产物

| 目标 / 工具包 | 字节 | KMDF 实际绑定 | SHA256 |
|---|---:|---|---|
| Win7 x86 / 19041 | 12288 | 1.9.7600 / 396 | `8575e251f6b47e33a7be202f813334935f1f247f003ff238bff54d89f4987e9a` |
| Win7 x64 / 19041 | 16384 | 1.9.7600 / 396 | `fae8d6e3f0df657bb897370977c98cca44a8badab348294deecaa4ae813fd15e` |
| Win10 x86 / 19041 | 15360 | 1.15.0 / 444 | `dd68753aa047775fcbed0944dfc93b9c9abe337d7cf04ae6f6c753f085010876` |
| Win10 x64 / 19041 | 18432 | 1.15.0 / 444 | `88f8b328e82368603f98b3aafffda2be5d0232432db7f753ba9c9c5de385adc8` |
| Win10 x64 / 26100 | 19456 | 1.15.0 / 444 | `09a7ef5f8052c90766d3ab9ed895eb5dc2a1425bf989da9927ef317bf9467bfa` |

最后一项与此前 x64 候选逐字节一致。原 HP 二进制绑定 **1.5.6000 / 387**，原 INF/协同安装器要求 **1.9**；本轮没有把这两项或新候选的版本混为一谈。

最终构建位于 `builds-final/`，每个目录含源副本、真实编译/分析/链接返回、依赖摘要、SYS、对应 INF 和 `structural-audit.json`。结构核对包括 PE 架构/系统最低值/校验和、重定位/NX/无可写可执行节、操作系统导入、框架表/入口、GS cookie 初始化调用及保护值、x86 调用约定和 x64 源码展开覆盖。旧系统导入来自对应官方 downlevel 库，仍需实际旧系统加载确认。

首轮旧工具包四项链接失败和后续恢复分别保留在 `build-target-results.json`、`build-target-retry.json`；最终加入 INF 输出后的五项为 `build-target-final.json`。没有覆盖首轮失败。没有声称结构检查证明所有控制流、并发或内核运行正确。

## 来源与源码独立重建

按[微软支持版本表](https://learn.microsoft.com/en-us/windows-hardware/drivers/other-wdk-downloads)取得 WDK 19041.5738。bootstrap 及三个 MSI/十六个 CAB 均只作数据解包，没有执行安装器。19 项载荷共 44,038,109 字节，长度/SHA1 匹配其 Burn 清单；1,801 项头/库按 MSI File/Component/Directory 表重建路径，并核对长度及已有 MsiFileHash。另取 SDK.CPP 10.0.19041.5 的 shared/ucrt 头。下载 SHA256、解包映射和工具输出摘要保存在 `toolchain/windows-driver-lab`；未独立核验 Authenticode 信任链，不将清单匹配描述为该项已完成。

[纯源码包](delivery-v2/m1136-ews-kernel-source.zip)含九项源码/许可证/构建说明及清单，21,544 字节，SHA256 `d91d6e78cac26b24282c15005b77be62c8debc5e6b5abc47f4b795dbed36adfc`。没有原厂二进制、Microsoft 工具链、OS 镜像、测试凭据或编译驱动。独立内核/构建/审计代码按 MIT 分发，外部 Microsoft 材料仍适用各自许可。

从该 ZIP 的排他解包目录，使用外部官方输入重建全部五项；每项最终 SYS 与 INF 均逐字节相同，结构核对也通过，见 `source-rebuild-result.json`。COFF 中间对象的 TimeDateStamp 不同，其余字节相同。首次交付核验曾因要求整个对象逐字节一致而停止，保留 `delivery-attempt1.json` 和 `delivery/` 初版；最终采用 v2，不把对象文件写成原样一致，也未修改对象来掩盖差异。

## 尚未关闭

XP/Vista、其他设备 ID、框架/内核 Verifier、真实安装/卸载/签名、正常与错误/取消/断连/PnP/电源竞争、选择性挂起和中断等待超时仍开放。Windows 7 的旧池可执行属性是该目标的兼容差异；详见[构建说明](BUILD.md)和[微软池类型契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/kernel/nx-and-execute-pool-types)。框架 1.9 本身支持更早系统，不能由此把候选宣称为 XP/Vista 兼容。

Windows 测试机恢复仍待用户对强制停止的答复，独立扫描仍待非敏感原稿状态；本轮没有替代这些确认。U02/G03/G04 只增加架构构建和源码交付证据，完整项目继续按[验收矩阵](../../full-driver/REIMPLEMENTATION-MATRIX.md)推进。

`verify_final.py` 的最终本地核验通过，记录在 `final-check.json`：前阶段 484 项输入中 477 项未变，七项变化均有匹配的旧副本；五项源码复建、工具链来源/解包摘要和目标输出一致。`current-source-pins.json` 与 `evidence-pins.json` 固定当前输入及本阶段材料。正式只读接口复核测试机为 `paused`，见 `windows-state-observation.json`；本核验不操作虚拟机、内核、USB 或安装器。
