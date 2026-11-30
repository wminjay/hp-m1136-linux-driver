# Windows 10 双架构组合验收包

## WIA 0.2.0.10 与配套 TWAIN

新版组合 ZIP 收录 WIA 0.2.0.10 和配套 TWAIN 的双架构候选及对应源码，沿用已核验的打印 0.1.1.1 和 Windows 10 EWS。主机验证了 23 个载荷成员，两次打包逐字节一致。WIA 的 INF 版本、四个 DLL 和 TWAIN 两个数据源均核对到实际验收的构建。打包工具继续验证旧归档，拒绝新旧 TWAIN 或 WIA 源码混装以及改写版本后重新计算清单。完整 Windows 安装、应用及正式签名仍待验收。[组合 ZIP](../../../toolchain/windows-driver-lab/windows-candidates-guard.TPZfH4/m1136-windows-10-evaluation.zip) · [核验回执](../../../toolchain/windows-driver-lab/windows-candidates-guard.TPZfH4/m1136-windows-10-evaluation.zip.receipt.json) · [扫描验收](../twain-production-winpe/REPORT.md#拦截-wia-与-twain-的并发扫描)

## 首版组合包

同一 ZIP 收录打印 0.1.1.1、WIA 0.2.0.9、TWAIN 和 Windows 10 x86/x64 EWS 候选，四组件均附对应源码。打印和 WIA 使用隔离重建所得文件。EWS 使用五目标源码复建中对应 Windows 10 的两份 INF 和 SYS，并与该工具包目标原构建逐字节核对。[包内说明](README.md) · [打印重建](../print-installation/REPORT.md#0111-对应源码与隔离重建) · [WIA 重建](../wia-installation/REPORT.md#0209-对应源码与隔离重建) · [EWS 构建与源码](../ews-kernel-legacy/REPORT.md)

本次从 TWAIN 验收 ZIP 的 101 份对应源码重新生成两架构数据源和 DSM 探针，重打包与通过 WinPE USBSCAN 的原 ZIP 逐字节一致。完整归档两次生成均为 2,336,327 字节，SHA-256 为 `a37ba99d6a93305626dfda394e7960f2adae2ab14865f22e54c394a474408721`。验证器核对 23 个载荷成员，拒绝篡改打印或 EWS 文件、重算外层清单和加入额外目录文件。另对归档中实际 WIA、TWAIN 与 EWS PE 复核两架构，检查嵌套 ZIP 的清单与 GPL、MIT 许可文本。34 项主机回归通过。[组合 ZIP](../../../toolchain/windows-driver-lab/windows-driver-candidates.Df3yL4/m1136-windows-10-evaluation.zip) · [验证工具](../../../tools/package_windows_candidates.py) · [TWAIN 重建回执](../../../toolchain/windows-driver-lab/windows-driver-candidates.Df3yL4/twain-rebuild.log) · [组合回执](../../../toolchain/windows-driver-lab/windows-driver-candidates.Df3yL4/verification.json)

该归档收录未签名的打印、WIA 和 EWS 候选。完整 Windows 上的组合安装、应用、回滚和正式签名仍待验收。
