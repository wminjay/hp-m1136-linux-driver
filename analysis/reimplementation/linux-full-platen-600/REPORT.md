# 600 dpi 整平板 RGB8 候选

候选配置 `full-platen-600-rgb-v1` 只接受 600 dpi、RGB8 和 `0 0 1169 850` 的完整平板请求。按设备选区单位推算，期望尺寸为 5100 × 7014，共 35,771,400 像素和 107,314,200 个 RGB 字节。现有高 DPI 默认上限仍为 9 Mi 像素。设备实际报告的尺寸和纸面覆盖范围仍待实扫。[候选预算](../../../driver_reimplementation/scanner_capture_profile.py)

- SANE 候选在启动 worker 前给匿名临时文件分配 112 MiB，并传固定的候选配置。仅启用构建选项的 SANE 支持这个请求。当 C 前端确认 worker 正常退出、完整交付且无尾随字节后，才发布图像。两个进程均核对设备报告宽度 5000–5200、行数 6900–7100，源平面行跨度最多 5632，像素最多 36 Mi。[SANE 前端](../../../driver_reimplementation/native/sane_m1136.c) · [worker](../../../tools/scan_sane_worker.py)
- 采集目录在记入设备占用和打开 USB 库前需至少还有 576 MiB 和 34,000 个 inode。SANE 由 C 进程先分配其 112 MiB 文件，随后 worker 检查采集盘的剩余空间。透过同一文件系统时，两项空间相加。采集盘预算覆盖 400 MiB 的持久回执、112 MiB 私有像素文件和余量。[采集入口](../../../tools/scan_capture_once.py)
- 采集通道在原生读取前按实际申请容量预留，合计 256 MiB、16,896 次原生调用。已同步并释放的历史不会返还预算。原生单次读取仍最多 16 KiB。完整协议帧合计最多 128 MiB、8192 帧，单帧载荷最多 1 MiB。候选最多保存 32,768 个文件或事件，事件日志最多 16 MiB，清单最多 8 MiB，最终图像最多 112 MiB。核验器使用同一候选预算，核对实际原生读取与帧、释放和像素。[原生读取](../../../driver_reimplementation/scanner_linux.py) · [独立核验](../../../tools/scan_capture_verify.py)

## 对应源码构建与合成测试

首次通过完整合成采集的 lab48 可在 ARMv6 构建目录按下方命令重建。缺少系统 CUPS 开发头文件时，使用 `--cups-include` 指定已缓存的开发头文件目录。

```sh
python3 tools/build_m1136_linux_deb.py --version '0.1.0~lab48' \
  --epoch 1796047628 --full-platen-600-rgb-candidate \
  --output m1136-independent_0.1.0~lab48_armhf.deb
python3 tools/build_m1136_linux_deb.py --version '0.1.0~lab48' \
  --epoch 1796047628 --source-output m1136-independent_0.1.0~lab48_source.tar.gz
```

从该提交的工作树在 Linux 上运行以下离线烟测。所需的 `sane/sane.h` 位于 `--sane-include` 指定的目录下。脚本启动实际 C 前端和 Python worker，以替身提供设备输入、权限和 USB 占用。

```sh
PYTHONPATH=. python3 analysis/reimplementation/linux-full-platen-600/verify.py \
  --sane-include /usr/include
```

本地 Linux aarch64 虚拟机的实际 C 前端通过上述测试，核对 107,314,200 个交付字节及 EOF。独立核验器返回 `known-scan-normal`，清单与原始输入共 7285 个文件，持久证据为 325,229,440 字节。模拟原生层预留了 107,941,604 字节，共 6936 次调用。完整采集和核验的 worker 峰值为 38,056 KiB。默认前端、错误模式和过大非整幅选区均未启动采集。模拟磁盘不足在记录 USB 占用前失败。普通和优化模式各通过 77 项相关回归，密封采集与配置加载入口分别核对 44 和 57 项，未访问实体 Pi。

## 整幅候选的会话期限

`b751c30` 对应的 ARMv6 合成采集在 180 秒会话期限到期时失败，已保存 69,064,200 个 RGB 字节，协议 RELEASE 未确认。当前整幅候选从会话开始、即申请扫描通道前起计 600 秒，涵盖 LOCK、SET、START、事件和 RELEASE。每次桥接操作使用总期限、当前命令期限及事件空闲期限中的最早值。命令和事件空闲各为 30 秒，默认采集总期限为 180 秒。到期后，已知无调用在途的本地句柄可在原有的 5 秒内关闭，仍保留未确认的协议占用。[候选预算](../../../driver_reimplementation/scanner_capture_profile.py) · [会话期限检查](../../../driver_reimplementation/scanner_session.py) · [ARMv6 合成测试日志](../../../toolchain/windows-driver-lab/pi-linux-fullplaten46.4Z5ynI/pi-fullplaten-smoke-armv6.txt)

合成测试给 C 前端及其 worker 共 900 秒，另外覆盖设置查询、独立核验和像素交付。失败时在删除临时证据目录前输出已取得的状态、失败原因、部分像素字节数、清单摘要和耗时；若故障发生于原生读写，还记录该步期限及故障观察时刻。[合成测试入口](verify.py)

调整后的 Linux aarch64 合成测试完成 107,314,200 字节交付，独立核验返回 `known-scan-normal`。另在临时测试副本中将每帧图像的原生读取推进 20 秒，第 30 帧恰逢 600 秒期限。SANE 返回 I/O 错误，摘要记录 9,440,100 个暂存像素字节、本地句柄关闭、协议 RELEASE 未确认。普通和优化模式各通过 146 项相关回归，覆盖候选和默认模式的命令、空闲和总期限。实体整幅的采集耗时仍待测量。[期限回归](../../../test_scanner_bridge.py)

## Pi ARMv6 构建

对应 `b751c30` 从源归档在 Pi 原生构建 lab46。包版本为 `0.1.0~lab46`、架构为 `armhf`。解包后核对 SANE ELF 属性为 ARMv6、VFPv2 和硬浮点调用约定。构建在私有目录完成。候选未安装，五小时实体空闲观察继续运行。

- 安装包 SHA-256 为 `897fb8f484251c50975bf64ae443cc16b48c7466ad67faa846900b96062432d9`。[ARM 安装候选](../../../toolchain/windows-driver-lab/pi-linux-fullplaten46.4Z5ynI/m1136-independent_0.1.0~lab46_armhf.deb)
- 对应源码 SHA-256 为 `e4c709d11959be5ac8d43145f30b23003c7811a11bad5396abd73546b106fe9c`。[对应源码](../../../toolchain/windows-driver-lab/pi-linux-fullplaten46.4Z5ynI/m1136-independent_0.1.0~lab46_source.tar.gz) · [Pi 构建记录](../../../toolchain/windows-driver-lab/pi-linux-fullplaten46.4Z5ynI/pi-build.txt)

真实 `scanimage` 从解包路径装载了候选模块并读到四档分辨率和标准平板几何。另在独立源码副本中按 USB 地址 4 准备一次性 600 dpi RGB8 完整平板 CLI 采集，Pi 上的 44 项密封入口模型通过，预览阶段未装载原生 USB 库，实际执行仍未消费。[候选 SANE 选项](../../../toolchain/windows-driver-lab/pi-linux-fullplaten46.4Z5ynI/pi-package-options.txt) · [密封准备回执](../../../toolchain/windows-driver-lab/pi-linux-fullplaten46.4Z5ynI/builder/analysis/reimplementation/scan-usb/capture-entry-prep/20261130-151604-3db904/ssh.stdout)

通过 eSCL 进行实体整幅验收时，显式请求 Platen、RGB24、双轴 600 dpi。以每英寸 300 为单位，偏移均为 0，宽为 2550，高为 3507。该矩形经 AirSane 与 SANE 换算为本候选四条边。常规 A4 预设使用更窄的宽度。已验证的 600 dpi、边长 2 英寸的选区从计划落盘到结果落盘约 47 秒，eSCL 曾收到三次 HTTP 102。[几何转换](../linux-airsane-service/implicit-region-v0.4.16.patch) · [600 dpi 选区实扫](../linux-scan-reconnect-retry/REPORT.md#整机断电后的恢复与-75600-dpi-实扫)

lab46 的 Pi 全链路合成验证与降优先级的 AirSane 构建并行。采集阶段达到 180 秒会话期限时，已暂存 69,064,200 个 RGB 字节。进程确认本地关闭，模拟 RELEASE 未确认，SANE 返回 I/O 错误且无图像交付。该次验证未通过，lab46 的整幅实体执行保持待验收。设备缓存传输计数仍为 86。[ARMv6 合成测试日志](../../../toolchain/windows-driver-lab/pi-linux-fullplaten46.4Z5ynI/pi-fullplaten-smoke-armv6.txt)

### lab48 原生包

Pi 已从 `4357f04` 对应源码原生构建带更新期限的 lab48。SANE ELF 为 ARMv6、VFPv2 和 armhf 硬浮点。候选未安装。

- ARM 安装包 SHA-256 为 `1d2b56fc68aa53b71f09d86f1a4d33798ba4ad2f205c93eef3e6dc318e34aaab`。[ARM 安装包](../../../toolchain/windows-driver-lab/pi-linux-fullplaten48.wmNlDX/m1136-independent_0.1.0~lab48_armhf.deb)
- 对应源码 SHA-256 为 `3c6ea5d9f6532d4da1a64a2f544e2257e48d7d6b3cf29f1e06fd4825f653d219`。[对应源码](../../../toolchain/windows-driver-lab/pi-linux-fullplaten48.wmNlDX/m1136-independent_0.1.0~lab48_source.tar.gz) · [Pi 构建回执](../../../toolchain/windows-driver-lab/pi-linux-fullplaten48.wmNlDX/pi-build.txt)

同一提交的 ARMv6 C SANE 前端从合成采集逐字节核对 5100 × 7014、107,314,200 字节 RGB 与 EOF。独立核验器返回 `known-scan-normal`，验证了 7285 个文件、325,229,432 字节证据及 6936 次模拟原生调用。采集与落盘耗时 356.918 秒，独立核验另外耗时 219.409 秒，worker 峰值 RSS 为 26,892 KiB。测试期间还有其他隔离构建及入口模型运行。USB 传输计数仍为 86，实体尺寸和耗时仍待验证。[ARMv6 合成回执](../../../toolchain/windows-driver-lab/pi-linux-fullplaten48.wmNlDX/pi-smoke.txt)

含更新期限的 `cb67c0b` 已为端口地址 4 准备新的整幅 CLI 包。Pi 上 48 项模型与预览通过，本机复核封存执行脚本为 92,325 字节，实体执行仍未消费。此包继承 600 秒采集余量，供空闲后已知 150 dpi 采集完成并确认 RELEASE 后执行。[新版一次性准备回执](../../../toolchain/windows-driver-lab/pi-sealed-next-scans.IGUdg1/builder/analysis/reimplementation/scan-usb/capture-entry-prep/20261130-154751-15b71e/ssh.stdout)

## 整幅选区的精确边界

SANE 整幅候选现在要求四条边均以正确的 16.16 定点值到达。越界输入即使被裁到平板最大值，或合法小数经取整落在同一设备刻度，也只按普通像素预算处理。显式修正后的边可重新参与整幅判定。普通选区仍沿用原舍入规则。[SANE 后端](../../../driver_reimplementation/native/sane_m1136.c)

AirSane lineart8 在名为 `m1136:flatbed` 的 SANE 设备路径上，逐项读取显式选区的整数，保留省略宽高时的默认选区。它在转换为 SANE 定点值前检查设备范围，同时允许可编码到最远边的 16.16 定点表示差。整数格式不合法、重复字段或越界时不会启动采集。[PWG 扫描语义 §8.1.3.1.19.1](https://ftp.pwg.org/pub/pwg/candidates/cs-sm20-scan10-20090410-5108.02.pdf) · [选区补丁](../linux-airsane-service/explicit-region-v0.4.16.patch)

Linux aarch64 隔离验证中，13 种越界、近似或畸形选区均无工作进程启动。150 dpi 默认、300 dpi 偏移和精确 600 dpi 请求分别返回 1275 × 1754、1200 × 1500 和 5100 × 7014 的合成 PNG。最后一项核对了 `--profile full-platen-600-rgb-v1` 和四条边。原 lineart7 的正常、截断、多余数据和 HTTP 102 流程再次通过。直接 SANE 夹具另核对了越界和取整边界的拒绝、修正后的精确整幅、107,314,200 个字节与 EOF。101 项相关回归通过。[eSCL 夹具](verify_escl_regions.py) · [直接 SANE 夹具](verify.py)

按 lineart7 顺序应用已有七份补丁，最后应用 `explicit-region-v0.4.16.patch` 后构建。用原 lineart7 打包参数，再附加该补丁为第十二项，即生成 lineart8。隔离打包验证重放了 lineart8 完整源码，旧参数继续生成 lineart7，原重建说明及补丁字节一致。此次验证模拟 ARM 打包平台信息，原生 ARMv6 及实体复验另行核对。[打包入口](../../../tools/build_m1136_airsane_deb.sh)

```sh
python3 -u analysis/reimplementation/linux-full-platen-600/verify_escl_regions.py \
  /path/to/airsaned AIRSANED_SHA256 --sane-include /usr/include
```

### lab52 的精确整幅候选

`669c6fc` 已在 Pi ARMv6 原生构建为 `0.1.0~lab52+fullplaten`。包内 SANE 动态库保留整幅实验选项，ELF 为 ARMv6 硬浮点。实际 Pi 的独立 C 验证确认普通构建仍拒绝整幅，实验构建也在启动 worker 前拒绝灰度、较大选区裁剪、越界和非标准定点舍入。USB 传输计数保持 86。候选留在暂存目录。[ARMv6 请求拒绝回执](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/pi-sane-guard.txt) · [ELF 核验](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/pi-lab52-elf.txt)

- ARM 安装包 SHA-256 为 `f5da173a03fd09b8d344fad080b3baa931b118cde9516cb7508c6d058233282c`。[ARM 安装包](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/m1136-independent_0.1.0~lab52+fullplaten_armhf.deb)
- 对应源码 SHA-256 为 `8ff816bdebacbfd7df68f4236b7d71815119125f0237b4d53266be62d12b8d8a`。[对应源码](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/m1136-independent_0.1.0~lab52+fullplaten_source.tar.gz) · [Pi 构建](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/pi-lab52-build.txt)

用 `669c6fc` 的精确几何 SANE 源码复编成私有模块后，Pi ARMv6 上同一个 lineart7 程序再次正确投影显式整幅请求。解码像素摘要及 107,517,133 字节 PNG 的文件摘要与原试验完全一致。并行编译期间，HTTP 在 350.131 秒的取图过程中发出 21 次 102，再以准确长度交付完整文档。USB 传输计数仍为 86。[兼容复验回执](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/pi-lineart7-new-sane.txt)

### lineart8 原生 ARMv6 候选

Pi 从固定的 AirSane 源码与八份补丁构建 lineart8。编译产物 SHA-256 为 `ab5211b7631c97888cbb92f695d2a6d9b6bd911814c59f15df81528335beaeee`，安装包 SHA-256 为 `9643d7d45db75761525bb57ef04175f7aa2108753705540c42d498dccc52d340`。解包复核了二进制、原始归档、许可证、补丁及重建说明，ELF 为 ARMv6 硬浮点。打包时 `dpkg-shlibdeps` 报告 ARM C++ ABI 符号警告，Pi 上对包内程序执行 `ldd -r` 未见缺失库或未定义符号。[原生构建](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/pi-build.txt) · [安装包](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/m1136-independent-airsane-lineart_0.4.16+lineart8_armhf.deb) · [包内文件和动态依赖](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/pi-lineart8-source-binding.txt)

在同一 Pi 上，13 种坏选区均返回空文档并且无 worker；150 dpi 默认、300 dpi 偏移及显式 600 dpi 整幅均返回精确尺寸的 PNG，整幅为 5100 × 7014。实验整幅使用私有 SANE 和合成输入。常规候选 lab53 与 lineart8 通过隔离安装及原样回退。实机整幅仍待验收。[ARMv6 组合验证](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/pi-lineart8-verification.txt) · [成对回退](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/pi-lifecycle-lab53-lineart8.txt)

精确文档回归另核对五种短、多余或无进展输入返回空的 503，正常彩色、线稿及延迟输入交付精确长度和像素。高熵整幅使用真实 SANE 前端与同一个 lineart8，取图 147.054 秒，先发送九次 102，再以 200 交付 107,517,133 字节 PNG。独立逐行解码得到 107,314,200 个 RGB 字节，SHA-256 为 `b3957fa8b83098897fc48f6de46ce7f889a1292f8d6159f51cbf2be0596093f2`，与合成输入一致。Pi USB 缓存计数前后均为 86。[图像交付回执](../../../toolchain/windows-driver-lab/pi-escl-regions.PJhyWs/pi-lineart8-verification.txt)

### lab55 的整平板安装候选

Pi ARMv6 已用 lab55 的对应源码和 `--full-platen-600-rgb-candidate` 构建 `0.1.0~lab55+fullplaten`。两个源码归档中的 70 个文件逐字节一致，解包后唯一内容差异是 SANE 动态库。该库为 ARMv6 硬浮点并包含精确整平板配置，常规 lab55 中的 SANE 库沿用常规像素预算。[原生构建](../../../toolchain/windows-driver-lab/pi-lab55-fullplaten.jeJ1T4/pi-build.txt) · [安装文件比较](../../../toolchain/windows-driver-lab/pi-lab55-fullplaten.jeJ1T4/pi-installed-files-comparison.txt)

- 候选安装包 SHA-256 为 `4e91afea17b4c63095a0ea6ef7c58d6887ca11ba0a5cfc7789259ccff21b9bec`。[ARM 安装包](../../../toolchain/windows-driver-lab/pi-lab55-fullplaten.jeJ1T4/m1136-independent_0.1.0~lab55+fullplaten_armhf.deb)
- 对应源码 SHA-256 为 `6965e071df48e915fafe478f519e0489a3e714aa141a7895b45ffb7526cd20b8`。[对应源码](../../../toolchain/windows-driver-lab/pi-lab55-fullplaten.jeJ1T4/m1136-independent_0.1.0~lab55+fullplaten_source.tar.gz) · [源码比较](../../../toolchain/windows-driver-lab/pi-lab55-fullplaten.jeJ1T4/source-comparison.txt)

在 Pi 上用候选对应源码编译的 SANE 模块和解包后的 lineart8 完成交付。5100 × 7014 的高熵合成 PNG 在 253.386 秒内取得，16 次 HTTP 102 后返回 200。独立 C 解码器核对全部 107,314,200 个 RGB 字节，像素与 PNG 摘要均和先前的参考一致。候选与 lineart8 通过隔离升级、回退及卸载，USB 缓存计数为 86。首轮夹具缺少独立 PNG 解码器的源文件，补齐后从新目录复跑通过。实体 600 dpi 整幅采集仍待验收。[隔离复验](../../../toolchain/windows-driver-lab/pi-lab55-fullplaten.jeJ1T4/pi-fullsize-retry.txt)

用解包后的 lineart9 与同一候选 SANE 源码复验，默认亮度和对比度下的 RGB 摘要和 PNG 摘要仍与参考一致。取图耗时 258.851 秒，16 次 HTTP 102 后返回 200。实际候选驱动与 lineart9 也通过隔离升级、回退及卸载，传输计数仍为 86。[lineart9 联合复验](../../../toolchain/windows-driver-lab/pi-lab55-lineart9-combined.lHzlvX/pi-pair-and-600.txt)

### lab56 安装包内模块的整幅取图

Pi 使用实际从 lab56 整平板包解出的 SANE 共享库 `81426ead…` 和 lineart9 包内程序 `51dbd35f…`。夹具在提交作业前验证 AirSane 进程载入的共享库路径及摘要。独立挂载和网络命名空间遮蔽 USB 节点，固定 worker 路径仅在该命名空间指向只读合成程序。夹具以 UID 1000 运行。[隔离预检](../../../toolchain/windows-driver-lab/pi-lab56-exact-fullscan.wrC9tV/pi-isolation-proof.txt) · [包内文件校验](../../../toolchain/windows-driver-lab/pi-lab56-exact-fullscan.wrC9tV/pi-package-pin.txt)

5100 × 7014 的 RGB PNG 在 257.630 秒内完成，先发送 16 次 HTTP 102，再用 HTTP 200 返回 107,517,133 字节。单独的 PNG 解码器按行核对了 107,314,200 个 RGB 字节。像素及 PNG 摘要分别为 `b3957fa8…6093f2` 与 `4238f114…a25cc1f`，均与参考读回一致。作业为 Completed／1 张，第二次取图返回 404。Pi 同时运行独立的 AirSane 构建，中途将夹具进程优先级调整到与构建相同。测试结束核对生产服务、真实 worker 文件、开机与 USB 连接，传输计数仍为 86。[完整交付回执](../../../toolchain/windows-driver-lab/pi-lab56-exact-fullscan.wrC9tV/pi-exact-fullscan.txt)

### 实体 600 dpi RGB8 整平板

Pi 使用 `20261130-200052-87890b` 封存包执行实体整幅彩扫，请求 600 dpi 和 `[0,0,1169,850]`。设备实报 5072 × 7013，共 106,709,808 个 RGB 字节。独立根核验通过 7,987 项原始帧、图像及采集记录，确认完整 PPM、协议释放和原生关闭。入口返回 0，按原活跃集自动恢复三个 CUPS unit。包括暂停、采集、独立复核和恢复在内的 SSH 窗口耗时约 622 秒。实际物理长度另行量测。[实体操作回执](../../../toolchain/windows-driver-lab/pi-post-idle-driver-binding.FZgyn4/builder/analysis/reimplementation/scan-usb/capture-execution/20261130-200741-7e6e55/ssh.stdout)

### 实体 600 dpi RGB8 经 eSCL 完整交付

Pi 临时启用 `lab56+fullplaten` 与历史 lineart9 安装包。客户端在私有 eSCL 套接字发起一个显式 RGB24 整平板作业，双轴 600 dpi，零偏移，区域为 2550 × 3507 个 1/300 英寸单位。一次 `NextDocument` 在 412 秒内先收到 27 次 HTTP 102，最后 HTTP 200 交付 **39,368,548 字节 PNG**。头部为 5072 × 7013 的 8 位每通道 RGB，PNG 密度字段为双轴 23,622 像素/米。

独立核验读取 7,987 项私有采集文件，重组 USB 原始帧并核对 PPM、正常 RELEASE 和两个原生通道关闭。C/libpng 逐行解码 HTTP 交付的 PNG，与同次 PPM 的 **106,709,808 个 RGB 字节**完全一致。PNG SHA-256 为 `6e84ef880b420b76d8838a12a684dd39743a4249e971b88e8bb8158a6a192f68`，原始采集清单 SHA-256 为 `1b87ab10f9e226a78d090b3b4edd7e2bca670e8df93dc625176b7b2cba3385e8`。图像和原始帧留在 Pi 私有目录。[图像及协议核验](../../../toolchain/windows-driver-lab/pi-lab56-escl-full-physical.k2FfMx/pi-physical-after-expiry.txt) · [PNG 元数据](../../../toolchain/windows-driver-lab/pi-lab56-escl-full-physical.k2FfMx/pi-physical-metadata.txt)

**作业状态验收失败。** 取图进行到第 19 次 HTTP 102 时，扫描器状态为 Processing，USB 仍有实际占用，作业列表已丢失这次任务。取图完成后扫描器回到 Idle，但同一个作业没有 Completed／1 张的终态记录。lineart9 的超时清理会在阻塞的 SANE 传输结束前移除活跃作业。测试以退出码 1 结束。自动回退恢复已安装的 lab33／lineart5、原 CUPS 活跃集和空闲接单的 `HP_M1136`，并复核原 USB 租约为空。完整图像随后从既有回执核验，同次作业只取图一次。lineart10 已在 Pi 实测修复作业状态，原作业在 133 秒时仍为 Processing，图像下载完毕后为 Completed／1 张。Mac 客户端整幅验收仍待完成。[修正版实体复验](../linux-airsane-service/JOB-RETENTION.md#600-dpi-整幅实体复验)[进行中的状态证据](../../../toolchain/windows-driver-lab/pi-lab56-escl-full-physical.k2FfMx/pi-window-monitor-status.txt) · [自动回退记录](../../../toolchain/windows-driver-lab/pi-lab56-escl-full-physical.k2FfMx/pi-physical-window.txt)
